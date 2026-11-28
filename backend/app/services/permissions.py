from sqlalchemy import select
from app.models import AccessPolicy, SourceRecord


def allowed_source_ids(db, user, as_of=None, project_id=None) -> set[str]:
    """Read only ACL metadata before retrieving any source content or graph facts."""
    visibilities = list(
        db.scalars(select(AccessPolicy.visibility).where(AccessPolicy.role == user.viewer_role))
    )
    if not visibilities:
        return set()
    stmt = select(SourceRecord.id, SourceRecord.allowed_user_ids).where(
        SourceRecord.visibility.in_(visibilities)
    )
    if user.project_ids is not None:
        stmt = stmt.where(SourceRecord.project_id.in_(user.project_ids))
    if project_id:
        stmt = stmt.where(SourceRecord.project_id == project_id)
    if as_of is not None:
        stmt = stmt.where(SourceRecord.recorded_at <= as_of, SourceRecord.timestamp <= as_of)
    return {sid for sid, acl in db.execute(stmt) if acl is None or user.id in acl}


def authorized_sources(db, user, as_of=None, project_id=None):
    ids = allowed_source_ids(db, user, as_of, project_id)
    return list(db.scalars(select(SourceRecord).where(SourceRecord.id.in_(ids)).order_by(SourceRecord.id)))
