from sqlalchemy import select
from fastapi import HTTPException
from app.models import AuditLog, Decision, Employee, GraphOutbox, SourceRecord, Task
from app.services.permissions import authorized_sources
from app.services.resolver import decision_views, visible_decisions
from app.services.extraction import extract_project
from app.timeutils import utcnow


def orphaned(db, user):
    sources = {s.id: s for s in authorized_sources(db, user)}
    current, _, _, _, _ = decision_views(db, visible_decisions(db, sources), sources, utcnow())
    result = []
    for d in current:
        employee = db.get(Employee, d.owner_id) if d.owner_id else None
        if not employee or not employee.active:
            result.append(
                {
                    "entity_id": d.id,
                    "kind": "decision",
                    "owner_id": d.owner_id,
                    "reason": "inactive_owner" if employee else "missing_owner",
                    "source_ids": d.source_ids,
                }
            )
    for task in db.scalars(select(Task).where(Task.source_id.in_(sources))):
        if sources[task.source_id].status in {"DONE", "CANCELLED", "CLOSED"}:
            continue
        employee = db.get(Employee, task.owner_id) if task.owner_id else None
        if not employee or not employee.active:
            result.append(
                {
                    "entity_id": task.source_id,
                    "kind": "task",
                    "owner_id": task.owner_id,
                    "reason": "inactive_owner" if employee else "missing_owner",
                    "source_ids": [task.source_id],
                }
            )
    return result


def reassign(db, user, request):
    sources = {s.id: s for s in authorized_sources(db, user)}
    target = db.get(Decision, request.entity_id)
    if target and not set(target.source_ids) <= set(sources):
        target = None
    if not target and request.entity_id in sources:
        target = db.get(Task, request.entity_id)
    if not target:
        raise HTTPException(404, "Resource not found")
    employee = db.get(Employee, request.owner_id)
    if not employee or not employee.active:
        raise HTTPException(422, "An active employee is required")
    previous = target.owner_id
    target.owner_id = employee.id
    db.add(
        AuditLog(
            actor_id=user.id,
            action="ownership.reassign",
            target_id=request.entity_id,
            details={"previous_owner": previous, "new_owner": employee.id, "reason": request.reason},
        )
    )
    db.flush()
    source_id = target.primary_source_id if isinstance(target, Decision) else target.source_id
    source = sources[source_id]
    extract_project(db, source.project_id)
    for sid in db.scalars(select(SourceRecord.id).where(SourceRecord.project_id == source.project_id)):
        outbox = db.get(GraphOutbox, sid)
        if outbox:
            outbox.status = "PENDING"
            outbox.generation += 1
    db.commit()
    return {"entity_id": request.entity_id, "owner_id": employee.id, "previous_owner_id": previous}
