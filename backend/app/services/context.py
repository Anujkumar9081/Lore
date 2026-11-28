from time import perf_counter
from uuid import uuid4
from app.models import ContextRequest, Project
from app.schemas import ContextPacket, Query, ResolutionStatus
from app.services.resolver import resolve


def retrieve_context(db, user, request, settings, graph_store=None):
    start = perf_counter()
    result = resolve(
        db,
        user,
        Query(
            question=request.task,
            project_id=request.project_id,
            as_of=request.as_of,
            limit=request.context_limit,
        ),
        graph_store=graph_store,
    )
    pids = {d.project_id for d in result.relevant_decisions or result.decision_history}
    pid = next(iter(pids)) if len(pids) == 1 else None
    project = db.get(Project, pid) if pid else None
    current = list(result.relevant_decisions)
    historical = [d for d in result.decision_history if d.decision_id not in {x.decision_id for x in current}]
    packet = ContextPacket(
        context_id=str(uuid4()),
        project_id=pid,
        project=project.name if project else None,
        task=request.task,
        resolution_status=result.resolution_status,
        current_decisions=current,
        historical_decisions=historical,
        constraints=[],
        responsible_people=result.ownership,
        authorized_conflicts=result.authorized_conflicts,
        unresolved_questions=result.uncertainty,
        evidence=result.evidence,
    )
    limit = min(request.max_bytes, settings.context_max_bytes)

    def rebuild():
        kept = {d.decision_id for d in packet.current_decisions + packet.historical_decisions}
        packet.authorized_conflicts = [
            c for c in result.authorized_conflicts if set(c["decision_ids"]) <= kept
        ]
        ids = {sid for d in packet.current_decisions + packet.historical_decisions for sid in d.source_ids}
        packet.evidence = [e for e in result.evidence if e.source_id in ids]
        packet.constraints = sorted({c for d in packet.current_decisions for c in d.constraints})
        owners = {d.owner_id for d in packet.current_decisions if d.owner_id}
        packet.responsible_people = [o for o in result.ownership if o["employee_id"] in owners]

    rebuild()
    while (
        len(packet.current_decisions) + len(packet.historical_decisions) > request.context_limit
        or len(packet.model_dump_json().encode()) > limit
    ):
        packet.truncated = True
        if packet.historical_decisions:
            packet.historical_decisions.pop(0)
        elif packet.current_decisions:
            packet.current_decisions.pop()
        else:
            # The task is supplied by the caller; do not let it consume the entire context budget.
            packet.task = packet.task[: max(40, len(packet.task) // 2)]
            packet.unresolved_questions = packet.unresolved_questions[:1]
            if len(packet.task) <= 40:
                break
        rebuild()
    if packet.truncated:
        packet.unresolved_questions.append(
            "Context was truncated to the requested limits; omitted evidence may affect completeness."
        )
        if packet.resolution_status == ResolutionStatus.SUPPORTED:
            packet.resolution_status = ResolutionStatus.PARTIALLY_SUPPORTED
    # Keep a fixed envelope reserve for the truncation message.
    if len(packet.model_dump_json().encode()) > limit:
        packet.current_decisions, packet.historical_decisions, packet.evidence = [], [], []
        packet.authorized_conflicts, packet.constraints, packet.responsible_people = [], [], []
        packet.unresolved_questions = ["The evidence does not fit this context budget. Increase max_bytes."]
        packet.resolution_status = ResolutionStatus.INSUFFICIENT_EVIDENCE
        packet.task = packet.task[:200]
        packet.truncated = True
    db.add(
        ContextRequest(
            id=packet.context_id,
            user_id=user.id,
            resolution_status=packet.resolution_status.value,
            latency_ms=int((perf_counter() - start) * 1000),
        )
    )
    db.commit()
    return packet
