import hashlib
import json
import re
from sqlalchemy import select, delete
from app.models import Decision, EntityCorrection, ExtractionResult, GraphEdge, SourceRecord, Task
from app.schemas import Claim, StructuredDecision
from app.services.entity_resolution import normalize
from app.timeutils import instant, iso

PATTERNS = [
    (
        "revision",
        re.compile(
            r"Final revision:\s*(?P<topic>.+?) is (?P<value>.+?), replacing (?P<old>.+?); reason:\s*(?P<reason>.+?)\.?$",
            re.I,
        ),
    ),
    ("initial", re.compile(r"^(?P<topic>.+?) approved as (?P<value>.+?) for the initial pilot\.?$", re.I)),
    (
        "proposal",
        re.compile(r"Initial proposal:\s*(?P<topic>.+?)\s*=\s*(?P<value>.+?)\.\s*Subject to review", re.I),
    ),
]
PROPOSALS = [
    re.compile(r"An alternative of (.+?) was discussed but not approved", re.I),
    re.compile(r"We should consider (.+?), but it is not signed off", re.I),
]


def decision_id(source_id):
    return f"DEC-{source_id}"


def topic_id(project_id, topic):
    return "TOP-" + hashlib.sha256(f"{project_id}:{topic.lower()}".encode()).hexdigest()[:16]


def add_edge(db, source, target, relation, source_ids, project_id):
    ids = sorted(set(source_ids))
    eid = hashlib.sha256(json.dumps([source, target, relation, ids]).encode()).hexdigest()
    if not db.get(GraphEdge, eid):
        db.add(
            GraphEdge(
                id=eid,
                source_node=source,
                target_node=target,
                relation=relation,
                source_ids=ids,
                project_id=project_id,
            )
        )


def extract_one(record, topic_anchors):
    structured = record.raw.get("decision")
    method, quality, sources = "deterministic", "EXPLICIT", [record.id]
    if structured:
        spec = StructuredDecision.model_validate(structured)
        method = "structured"
    else:
        spec = None
        for _, pattern in PATTERNS:
            if match := pattern.search(record.body):
                data = match.groupdict()
                spec = StructuredDecision(
                    topic=data["topic"].strip().lower(),
                    selected_value=data["value"].strip(),
                    rationale=data.get("reason"),
                    alternatives=[data["old"]] if data.get("old") else [],
                )
                break
        if not spec:
            for pattern in PROPOSALS:
                if match := pattern.search(record.body):
                    topic = "unresolved topic"
                    if len(topic_anchors) == 1:
                        topic, anchor = next(iter(topic_anchors.items()))
                        sources.append(anchor)
                    quality = "INFERRED"
                    spec = StructuredDecision(topic=topic, selected_value=match.group(1).strip())
                    break
    if not spec:
        return None
    if record.raw.get("original", {}).get("unresolved_references"):
        quality = "INFERRED"
    status = record.status
    # A message or meeting cannot become an approved decision just by mentioning approval.
    if record.kind != "document":
        status = "PROPOSED"
    status = {"DRAFT": "PROPOSED", "UNAPPROVED": "PROPOSED"}.get(status, status)
    if status not in {"PROPOSED", "APPROVED", "REJECTED", "REVOKED"}:
        status = "UNKNOWN"
    effective = instant(spec.valid_from) if spec.valid_from else record.timestamp
    approved_at = (
        instant(spec.approved_at)
        if spec.approved_at
        else (record.timestamp if status == "APPROVED" else None)
    )
    supersedes = spec.supersedes_decision_id
    if record.raw.get("supersedes_source_id"):
        supersedes = decision_id(record.raw["supersedes_source_id"])
    return dict(
        id=decision_id(record.id),
        primary_source_id=record.id,
        project_id=record.project_id,
        topic=spec.topic.lower().strip(),
        selected_value=spec.selected_value,
        title=record.title,
        rationale=spec.rationale,
        alternatives=spec.alternatives,
        constraints=spec.constraints,
        owner_id=spec.owner_id,
        approved_by=spec.approved_by,
        approval_status=status,
        verification_status="EVIDENCE_CHECKED" if quality == "EXPLICIT" else "PENDING_REVIEW",
        valid_from=effective,
        valid_to=instant(spec.valid_to),
        approved_at=approved_at,
        recorded_at=record.recorded_at,
        supersedes_decision_id=supersedes,
        revokes_decision_id=spec.revokes_decision_id,
        source_ids=sources,
        _method=method,
        _quality=quality,
    )


def extract_project(db, project_id):
    """Reconcile only the affected project; graph outbox writes remain incremental.

    Topic inference is explicitly attributed to its anchor source so restricted or
    future anchors cannot leak through an otherwise accessible proposal.
    """
    records = list(db.scalars(select(SourceRecord).where(SourceRecord.project_id == project_id)))
    anchors = {}
    for record in sorted(records, key=lambda r: (r.timestamp is None, r.timestamp, r.id)):
        data = extract_one(record, {})
        if data and data["topic"] != "unresolved topic" and data["_quality"] == "EXPLICIT":
            anchors.setdefault(data["topic"], record.id)
    for record in records:
        data = extract_one(record, anchors)
        if data:
            method, quality = data.pop("_method"), data.pop("_quality")
            for field, reference in record.raw.get("original", {}).get("unresolved_references", {}).items():
                correction = db.get(EntityCorrection, (normalize(reference), project_id))
                if not correction:
                    continue
                if field in {"decision.owner_id", "decision.approved_by"}:
                    data[field.split(".")[1]] = correction.employee_id
                elif field == "author_id":
                    record.author_id = correction.employee_id
            existing = db.get(Decision, data["id"])
            if not existing:
                db.add(Decision(**data))
            else:
                # Ownership reassignment is an audited operation; re-import must preserve it.
                for key, value in data.items():
                    if key != "owner_id" or not existing.owner_id:
                        setattr(existing, key, value)
            excerpt = record.body or json.dumps(record.raw.get("decision", {}), ensure_ascii=False)
            claim = Claim(
                claim_id=f"CLAIM-{record.id}",
                entity_id=data["id"],
                extracted_value=data["selected_value"],
                source_record_id=record.id,
                evidence_excerpt=excerpt,
                extraction_method=method,
                evidence_quality=quality,
                timestamp=iso(record.timestamp),
                verification_status=data["verification_status"],
            )
            db.merge(
                ExtractionResult(
                    id=claim.claim_id,
                    source_id=record.id,
                    claim=claim.model_dump(),
                    review_status=claim.verification_status,
                )
            )
        add_edge(db, record.id, record.project_id, "RELATED_TO", [record.id], project_id)
        if record.author_id:
            add_edge(db, record.id, record.author_id, "AUTHORED_BY", [record.id], project_id)
        if record.kind == "task":
            task = db.get(Task, record.id)
            db.execute(
                delete(GraphEdge).where(
                    GraphEdge.source_node == record.id, GraphEdge.relation == "ASSIGNED_TO"
                )
            )
            if task and task.owner_id:
                add_edge(db, record.id, task.owner_id, "ASSIGNED_TO", [record.id], project_id)
            cited = db.get(SourceRecord, task.source_doc) if task and task.source_doc else None
            if cited and cited.project_id == project_id:
                add_edge(db, record.id, cited.id, "SUPPORTED_BY", [record.id, cited.id], project_id)
    db.flush()
    decisions = list(db.scalars(select(Decision).where(Decision.project_id == project_id)))
    for d in decisions:
        # Replace only this derived node's edges, not unrelated graph state.
        db.execute(delete(GraphEdge).where(GraphEdge.source_node == d.id))
        for sid in d.source_ids:
            add_edge(db, d.id, sid, "SUPPORTED_BY", d.source_ids, project_id)
        add_edge(db, d.id, topic_id(project_id, d.topic), "RELATED_TO", d.source_ids, project_id)
        if d.owner_id:
            add_edge(db, d.id, d.owner_id, "OWNED_BY", d.source_ids, project_id)
        if d.approved_by:
            add_edge(db, d.id, d.approved_by, "APPROVED_BY", d.source_ids, project_id)
        for target, rel in [(d.supersedes_decision_id, "SUPERSEDES"), (d.revokes_decision_id, "REVOKES")]:
            old = db.get(Decision, target) if target else None
            if old and old.project_id == project_id and old.topic == d.topic:
                add_edge(db, d.id, old.id, rel, [*d.source_ids, *old.source_ids], project_id)
    # Explicit cross-record references; no inferred approver or owner associations.
    for record in records:
        for target in re.findall(r"\b(?:See|see)\s+([\w-]+)\b", record.body):
            cited = db.get(SourceRecord, target)
            if cited and cited.project_id == project_id:
                add_edge(db, record.id, target, "MENTIONED_IN", [record.id, target], project_id)
    db.flush()
