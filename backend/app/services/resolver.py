import re
from sqlalchemy import select
from app.models import AuditLog, Decision, Employee, Project, Task
from app.schemas import DecisionView, KnowledgeResponse, ResolutionStatus
from app.services.authority import authority
from app.services.conflicts import detect_conflicts
from app.services.evidence import evidence_view, redact, supporting_sources, supports
from app.services.extraction import topic_id
from app.services.permissions import allowed_source_ids, authorized_sources, is_workbook_source
from app.services.retrieval import interpret, rank_sources, relevant_topics
from app.services.temporal import resolve_timeline
from app.timeutils import instant, iso, utcnow


def visible_decisions(db, sources):
    candidates = db.scalars(select(Decision).where(Decision.primary_source_id.in_(sources))).all()
    return [d for d in candidates if set(d.source_ids) <= set(sources)]


def resolve_date(query):
    if query.as_of:
        return instant(query.as_of), None
    if match := re.search(
        r"\b(20\d\d-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?)\b", query.question
    ):
        try:
            return instant(match.group(1)), None
        except ValueError:
            return utcnow(), "Provide a valid ISO as_of timestamp."
    if re.search(
        r"\b(on|as of|before|in)\s+(?:January|February|March|April|May|June|July|August|September|October|November|December|yesterday|last)\b",
        query.question,
        re.I,
    ):
        return (
            utcnow(),
            "The historical time is ambiguous. Provide as_of as an ISO timestamp (naive times use IST).",
        )
    return utcnow(), None


def decision_views(db, decisions, sources, at):
    projects = {
        p.id: p for p in db.scalars(select(Project).where(Project.id.in_({d.project_id for d in decisions})))
    }
    reasons, authority_ids, verified = {}, set(), []
    for d in decisions:
        if not supports(d, sources[d.primary_source_id]):
            continue
        verified.append(d)
        authoritative, reason = authority(d, projects[d.project_id], sources[d.primary_source_id])
        reasons[d.id] = reason
        if authoritative:
            authority_ids.add(d.id)
    current, states, ends, uncertainty = resolve_timeline(verified, authority_ids, at)
    ids = {d.id for d in verified}
    views = {}
    for d in verified:
        owner_id = d.owner_id
        # Reconstruct ownership from the audit trail without exposing future owners.
        changes = db.scalars(
            select(AuditLog)
            .where(
                AuditLog.action == "ownership.reassign", AuditLog.target_id == d.id, AuditLog.created_at > at
            )
            .order_by(AuditLog.created_at.desc())
        )
        for change in changes:
            owner_id = change.details.get("previous_owner")
        # Future timestamps and endpoints from inaccessible sources never enter this projection.
        views[d.id] = DecisionView(
            decision_id=d.id,
            topic_id=topic_id(d.project_id, d.topic),
            topic=redact(d.topic),
            project_id=d.project_id,
            title=redact(d.title),
            selected_value=redact(d.selected_value),
            status=states[d.id],
            approval_status=d.approval_status,
            verification_status=d.verification_status,
            rationale=redact(d.rationale) if d.rationale else None,
            owner_id=owner_id,
            approved_by=d.approved_by,
            approved_at=iso(d.approved_at),
            created_at=iso(sources[d.primary_source_id].timestamp),
            recorded_at=iso(d.recorded_at),
            valid_from=iso(d.valid_from),
            valid_to=iso(ends.get(d.id, d.valid_to)),
            supersedes_decision_id=d.supersedes_decision_id if d.supersedes_decision_id in ids else None,
            source_ids=supporting_sources(d, sources),
            constraints=[redact(c) for c in d.constraints],
            alternatives=[redact(v) for v in d.alternatives],
            authority_reason=reasons[d.id],
        )
    return current, verified, views, states, uncertainty


def task_views(db, sources):
    result = []
    for task in db.scalars(select(Task).where(Task.source_id.in_(sources))):
        source = sources[task.source_id]
        result.append(
            {
                "task_id": task.source_id,
                "title": redact(source.title),
                "status": source.status,
                "owner_id": task.owner_id,
                "due_date": task.due_date,
                "source_doc": task.source_doc if task.source_doc in sources else None,
            }
        )
    return result


def resolve(db, user, query, graph_store=None):
    at, ambiguity = resolve_date(query)
    if ambiguity:
        return KnowledgeResponse(
            answer=ambiguity,
            resolution_status=ResolutionStatus.INSUFFICIENT_EVIDENCE,
            uncertainty=[ambiguity],
        )
    # Tasks without creation times are available only for present-time responsibilities.
    sources = {s.id: s for s in authorized_sources(db, user, at, query.project_id)}
    if not query.as_of and not re.search(r"20\d\d-\d\d-\d\d", query.question):
        for s in authorized_sources(db, user, project_id=query.project_id):
            if s.kind == "task" and s.timestamp is None:
                sources[s.id] = s
    if query.workbook_only:
        sources = {sid: source for sid, source in sources.items() if is_workbook_source(source)}
    if not sources:
        return KnowledgeResponse(
            answer="No accessible evidence is available for this request.",
            resolution_status=ResolutionStatus.ACCESS_DENIED
            if query.project_id or user.viewer_role == "External"
            else ResolutionStatus.NO_RELEVANT_CONTEXT,
        )
    projects = interpret(db, query, sources)
    if not projects and graph_store and graph_store.driver:
        # Neo4j returns candidate IDs only. SQL rehydrates and reauthorizes facts.
        seeds = [s.id for s in rank_sources(db, query.question, sources, min(query.limit, 10))]
        try:
            neighbors = graph_store.neighborhood(seeds, set(sources), depth=2, limit=200) or set()
            linked = [d for d in visible_decisions(db, sources) if d.id in neighbors]
            pids = {d.project_id for d in linked}
            projects = list(db.scalars(select(Project).where(Project.id.in_(pids))))
        except Exception:
            pass
    if not projects:
        matches = rank_sources(db, query.question, sources, query.limit)
        if not matches:
            return KnowledgeResponse(
                answer="No relevant authorized evidence was found.",
                resolution_status=ResolutionStatus.NO_RELEVANT_CONTEXT,
            )
        return KnowledgeResponse(
            answer="Relevant source excerpts are available, but a unique project or approved decision could not be established.",
            resolution_status=ResolutionStatus.PARTIALLY_SUPPORTED,
            evidence=[evidence_view(s) for s in matches],
            uncertainty=["Specify a project and decision topic."],
        )
    pids = {p.id for p in projects}
    sources = {sid: s for sid, s in sources.items() if s.project_id in pids}
    decisions = visible_decisions(db, sources)
    topics = relevant_topics(query, decisions, projects)
    decisions = [d for d in decisions if d.topic in topics]
    current, verified, views, states, uncertainty = decision_views(db, decisions, sources, at)
    conflicts = detect_conflicts(current, verified, states)
    unresolved = any(not c["resolved"] for c in conflicts)
    history = sorted([views[d.id] for d in verified], key=lambda d: (d.valid_from or "", d.decision_id))
    selected = [views[d.id] for d in current]
    if (
        re.search(
            r"\b(before (?:the )?(?:migration|change)|previously|prior (?:to|decision))\b",
            query.question,
            re.I,
        )
        and not query.as_of
    ):
        selected = [v for v in history if v.status == "SUPERSEDED"]
        if selected:
            latest = max(v.valid_from or "" for v in selected)
            selected = [v for v in selected if v.valid_from == latest]
    tasks = []
    if re.search(r"\b(tasks?|pending|responsibilities|handover|handoff)\b", query.question, re.I):
        tasks = [t for t in task_views(db, sources) if t["status"] not in {"DONE", "CLOSED", "CANCELLED"}]
        if not query.as_of and tasks:
            uncertainty.append(
                "The workbook has no task creation timestamps; these are present-state responsibilities."
            )
    cited_ids = set(sid for view in history for sid in view.source_ids)
    cited_ids.update(t["task_id"] for t in tasks)
    graph_references = list(views)
    if graph_store and graph_store.driver and views:
        try:
            neighbors = (
                graph_store.neighborhood(
                    [v.decision_id for v in selected][:20], set(sources), depth=2, limit=200
                )
                or set()
            )
            graph_references.extend(sorted(neighbors & cited_ids))
        except Exception:
            pass
    if unresolved:
        status = ResolutionStatus.UNRESOLVED_CONFLICT
        answer = "Conflicting approved decisions remain unresolved: " + "; ".join(
            f"{v.topic}: {v.selected_value} [{', '.join(v.source_ids)}]" for v in selected
        )
    elif selected:
        status = ResolutionStatus.SUPPORTED
        answer = " ".join(
            f"{v.topic.capitalize()}: {v.selected_value}. "
            + (f"Reason: {v.rationale}. " if v.rationale else "No explicit rationale is recorded. ")
            + f"Evidence: {', '.join(v.source_ids)}."
            for v in selected
        )
        if any(c["kind"] == "APPROVED_VS_PROPOSAL" for c in conflicts):
            answer += " Conflicting unapproved proposals do not replace this decision."
        if ("why" in query.question.lower() or "reason" in query.question.lower()) and any(
            not v.rationale for v in selected
        ):
            status = ResolutionStatus.PARTIALLY_SUPPORTED
            uncertainty.append(
                "An approved value is supported, but its rationale is not explicitly recorded."
            )
    elif tasks:
        status = ResolutionStatus.SUPPORTED
        answer = "Pending responsibilities: " + "; ".join(
            f"{t['title']} ({t['status']}, owner {t['owner_id'] or 'unknown'}) [{t['task_id']}]"
            for t in tasks
        )
    else:
        status = ResolutionStatus.INSUFFICIENT_EVIDENCE if decisions else ResolutionStatus.NO_RELEVANT_CONTEXT
        answer = "No effective approved decision is supported by the available evidence."
        uncertainty.append(
            "Approval, effective date, or supporting evidence is missing, expired, or revoked."
        )
        fallback_sources = sources if query.workbook_only else {
            sid: source
            for sid, source in sources.items()
            if (source.raw.get("original") or {}).get("provider") in {"GitHub", "Slack"}
        }
        matches = rank_sources(db, query.question, fallback_sources, query.limit)
        if matches:
            cited_ids.update(source.id for source in matches)
            status = ResolutionStatus.PARTIALLY_SUPPORTED
            answer += " Relevant imported records are available in Evidence."
    if uncertainty and status == ResolutionStatus.SUPPORTED and not tasks:
        status = ResolutionStatus.PARTIALLY_SUPPORTED
    ownership = []
    for owner in sorted({v.owner_id for v in selected if v.owner_id}):
        employee = db.get(Employee, owner)
        if employee:
            ownership.append({"employee_id": owner, "name": employee.name, "active": employee.active})
    ownership_question = re.sub(r"approval owner", "", query.question, flags=re.I)
    if tasks and selected:
        answer += (
            " Pending responsibilities: "
            + "; ".join(
                f"{t['title']} ({t['status']}, owner {t['owner_id'] or 'unknown'}) [{t['task_id']}]"
                for t in tasks
            )
            + "."
        )
    if ownership and re.search(r"\b(owner|owns|responsible)\b", ownership_question, re.I):
        answer += " Responsible: " + ", ".join(o["name"] for o in ownership) + "."
    if selected and re.search(r"\b(who approved|approver|signed off)\b", query.question, re.I):
        for view in selected:
            approver = db.get(Employee, view.approved_by) if view.approved_by else None
            if approver:
                answer += f" Approval recorded for {approver.name} [{', '.join(view.source_ids)}]."
            else:
                answer += " The source records approval but does not identify the approver."
                uncertainty.append(
                    "An approver identity is not supplied; the author is not assumed to be the approver."
                )
                if not unresolved:
                    status = ResolutionStatus.PARTIALLY_SUPPORTED
    if selected and re.search(r"\bwhen\b", query.question, re.I):
        answer += " " + " ".join(
            f"{v.selected_value} is effective from {v.valid_from}." for v in selected if v.valid_from
        )
    if any(v.owner_id is None for v in selected) and re.search(
        r"\b(owner|owns|responsible)\b", ownership_question, re.I
    ):
        uncertainty.append(
            "Decision ownership is not recorded; document authors are not assumed to be owners."
        )
        status = ResolutionStatus.PARTIALLY_SUPPORTED if not unresolved else status
    # Re-check ACLs immediately before producing any evidence, history, names or IDs.
    final_ids = allowed_source_ids(db, user, project_id=query.project_id)
    if not cited_ids <= final_ids:
        return KnowledgeResponse(
            answer="No accessible evidence is available for this request.",
            resolution_status=ResolutionStatus.ACCESS_DENIED,
        )
    return KnowledgeResponse(
        answer=redact(answer),
        resolution_status=status,
        relevant_decisions=selected,
        rationale=sorted({v.rationale for v in selected if v.rationale}),
        ownership=ownership,
        decision_history=history,
        evidence=[evidence_view(sources[sid]) for sid in sorted(cited_ids)],
        authorized_conflicts=conflicts,
        uncertainty=uncertainty,
        graph_references=graph_references,
        tasks=tasks,
    )
