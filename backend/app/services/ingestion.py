import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, BadZipFile
import pandas as pd
from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import select, delete
from app.models import (
    AccessPolicy,
    Document,
    Employee,
    GraphOutbox,
    IngestionJob,
    Meeting,
    Message,
    Project,
    Role,
    SourceRecord,
    Task,
)
from app.schemas import RecordInput
from app.services.embeddings import embed
from app.services.entity_resolution import resolve_employee
from app.services.extraction import extract_project
from app.timeutils import instant


def check_workbook(file):
    try:
        with ZipFile(file) as archive:
            if len(archive.infolist()) > 2000 or sum(i.file_size for i in archive.infolist()) > 50_000_000:
                raise ValueError("Workbook exceeds expanded size limit")
            if any("vbaProject" in i.filename for i in archive.infolist()):
                raise ValueError("Macro-enabled workbooks are not accepted")
    except BadZipFile:
        raise ValueError("Expected a valid .xlsx workbook") from None
    if hasattr(file, "seek"):
        file.seek(0)


def validate_references(db, record):
    if not db.get(Project, record.project_id):
        raise ValueError("Unknown project reference")
    references = [(record, "author_id"), (record, "owner_id")]
    if record.decision:
        references.extend([(record.decision, "owner_id"), (record.decision, "approved_by")])
    for holder, field in references:
        reference = getattr(holder, field)
        if reference and not db.get(Employee, reference):
            resolution = resolve_employee(db, reference, record.project_id)
            if resolution["employee_id"]:
                setattr(holder, field, resolution["employee_id"])
            else:
                # Keep ambiguous references in the original record for review.
                field_path = field if holder is record else f"decision.{field}"
                original = dict(record.original)
                unresolved = dict(original.get("unresolved_references", {}))
                unresolved[field_path] = reference
                original["unresolved_references"] = unresolved
                record.original = original
                setattr(holder, field, None)
    if record.kind != "task" and not record.timestamp:
        raise ValueError("A source timestamp is required")
    if record.decision:
        for value in [record.decision.approved_at, record.decision.valid_from, record.decision.valid_to]:
            instant(value)
        if record.decision.valid_from and record.decision.valid_to:
            if instant(record.decision.valid_to) <= instant(record.decision.valid_from):
                raise ValueError("valid_to must be later than valid_from")


def import_records(db, records, issues=None):
    job = IngestionJob(counts={}, issues=issues or [])
    db.add(job)
    db.flush()
    counts = {"inserted": 0, "duplicates": 0, "rejected": len(issues or [])}
    problems = list(issues or [])
    affected = set()
    for index, record in enumerate(records):
        try:
            record = RecordInput.model_validate(record)
            input_data = record.model_dump(mode="json")
            checksum = hashlib.sha256(
                json.dumps(input_data, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            old = db.get(SourceRecord, record.id)
            if old:
                if old.checksum != checksum:
                    raise ValueError(
                        "ID already exists with different content; submit a new correction record with an explicit supersedes link"
                    )
                counts["duplicates"] += 1
                continue
            validate_references(db, record)
            data = record.model_dump(mode="json")
            data["_input"] = input_data
            status = record.status.strip().upper().replace(" ", "_")
            source = SourceRecord(
                id=record.id,
                kind=record.kind,
                project_id=record.project_id,
                title=record.title or f"{record.kind.title()} {record.id}",
                body=record.body,
                status=status,
                author_id=record.author_id,
                visibility=record.visibility.strip(),
                allowed_user_ids=record.allowed_user_ids,
                timestamp=instant(record.timestamp),
                recorded_at=instant(record.recorded_at or record.timestamp),
                raw=data,
                checksum=checksum,
                embedding=embed(record.title + " " + record.body),
            )
            db.add(source)
            db.flush()
            if record.kind == "document":
                db.add(Document(source_id=record.id, supersedes_source_id=record.supersedes_source_id))
            elif record.kind == "message":
                db.add(Message(source_id=record.id, channel=record.channel))
            elif record.kind == "meeting":
                db.add(Meeting(source_id=record.id, chair_id=record.author_id))
            else:
                db.add(
                    Task(
                        source_id=record.id,
                        owner_id=record.owner_id,
                        due_date=record.due_date,
                        source_doc=record.source_doc,
                    )
                )
            db.add(GraphOutbox(source_id=record.id))
            affected.add(record.project_id)
            counts["inserted"] += 1
        except (ValidationError, ValueError) as exc:
            counts["rejected"] += 1
            # Only field/error categories are reported; no rejected confidential body is echoed.
            message = "Invalid record schema" if isinstance(exc, ValidationError) else str(exc)
            problems.append({"row": index + 1, "error": message})
    db.flush()
    for pid in affected:
        extract_project(db, pid)
        # Some old proposals gain a supported topic or a supersession target when an out-of-order record arrives.
        for sid in db.scalars(select(SourceRecord.id).where(SourceRecord.project_id == pid)):
            outbox = db.get(GraphOutbox, sid)
            if outbox:
                outbox.status = "PENDING"
                outbox.generation += 1
    job.counts, job.issues = counts, problems
    job.status = "COMPLETED_WITH_ERRORS" if problems else "COMPLETED"
    db.commit()
    return job


def import_workbook(db, file, mapping_path=None):
    check_workbook(file)
    mapping_path = mapping_path or Path(__file__).parents[2] / "datasets/mapping.json"
    mapping = json.loads(Path(mapping_path).read_text())
    book = load_workbook(file, read_only=True, data_only=False)
    sheets, issues = {}, []
    for name, config in mapping["sheets"].items():
        if name not in book.sheetnames:
            raise ValueError(f"Missing required sheet: {name}")
        values = list(book[name].values)
        if not values:
            raise ValueError(f"Empty sheet: {name}")
        columns = list(values[0])
        missing = set(config["required"]) - set(columns)
        if missing:
            raise ValueError(f"Missing required columns in {name}: {', '.join(sorted(missing))}")
        rows = []
        for i, row in enumerate(values[1:], 2):
            if all(x is None for x in row):
                continue
            if any(isinstance(x, str) and x.startswith("=") for x in row):
                issues.append({"sheet": name, "row": i, "error": "Formulas are not permitted in source data"})
                continue
            rows.append(dict(zip(columns, row)))
        # Pandas normalizes missing cells while retaining original strings and IDs.
        frame = pd.DataFrame(rows, dtype=object)
        sheets[name] = frame.where(pd.notna(frame), None).to_dict(orient="records")
    book.close()
    # The provided role table is authoritative for each listed role, including a
    # new empty/None rule. Re-importing a tightened policy must revoke old grants.
    for name, config in mapping["sheets"].items():
        if config["kind"] == "access":
            role_column = config["fields"]["role"]
            roles = {row.get(role_column) for row in sheets[name] if row.get(role_column)}
            db.execute(delete(AccessPolicy).where(AccessPolicy.role.in_(roles)))
    for name, config in mapping["sheets"].items():
        kind = config["kind"]
        if kind not in {"people", "projects", "access"}:
            continue
        for i, row in enumerate(sheets[name], 2):
            r = {key: row.get(column) for key, column in config["fields"].items()}
            if kind == "people":
                if not r.get("id") or not r.get("name"):
                    issues.append({"sheet": name, "row": i, "error": "Missing person ID or name"})
                    continue
                existing = db.get(Employee, r["id"])
                if not existing:
                    db.add(Employee(**r))
                elif existing.name != r["name"]:
                    issues.append(
                        {
                            "sheet": name,
                            "row": i,
                            "error": "Conflicting person ID; review the identity association",
                        }
                    )
            elif kind == "projects":
                if not r.get("id") or not r.get("name"):
                    issues.append({"sheet": name, "row": i, "error": "Missing project ID or name"})
                    continue
                existing = db.get(Project, r["id"])
                if not existing:
                    db.add(Project(**r))
                elif existing.name != r["name"]:
                    issues.append(
                        {"sheet": name, "row": i, "error": "Conflicting project ID; review the association"}
                    )
            else:
                if not r.get("role"):
                    continue
                if not db.get(Role, r["role"]):
                    db.add(Role(name=r["role"]))
                    db.flush()
                for visibility in (r.get("visibility") or "").split(";"):
                    visibility = visibility.strip()
                    if visibility and visibility.lower() != "none":
                        key = f"{r['role']}:{visibility}"
                        if not db.get(AccessPolicy, key):
                            db.add(AccessPolicy(id=key, role=r["role"], visibility=visibility))
            db.flush()
    db.flush()
    records = []
    for name, config in mapping["sheets"].items():
        if config["kind"] not in {"document", "message", "meeting", "task"}:
            continue
        for row in sheets[name]:
            r = {
                key: row.get(column)
                for key, column in config["fields"].items()
                if row.get(column) is not None
            }
            r.update(
                kind=config["kind"],
                original={str(k): v.isoformat() if hasattr(v, "isoformat") else v for k, v in row.items()},
            )
            for key in ["timestamp", "due_date", "recorded_at"]:
                if hasattr(r.get(key), "isoformat"):
                    r[key] = r[key].isoformat()
            records.append(r)
    return import_records(db, records, issues)
