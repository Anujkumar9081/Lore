from sqlalchemy import and_, or_, select
from app.models import AccessPolicy, SourceRecord

WORKBOOK_ID_COLUMNS = {"document": "doc_id", "message": "message_id", "task": "task_id", "meeting": "meeting_id"}


def allowed_source_ids(db, user, as_of=None, project_id=None) -> set[str]:
    """Read only ACL metadata before retrieving any source content or graph facts."""
    visibilities = list(
        db.scalars(select(AccessPolicy.visibility).where(AccessPolicy.role == user.viewer_role))
    )
    if not visibilities:
        return set()
    # Internal readers can receive connector records through individual grants.
    # Agent grants additionally require an explicit project scope.
    may_receive_import = "Internal" in visibilities and (
        user.project_ids is not None if user.is_agent else "knowledge:read" in user.scopes
    )
    visibility = SourceRecord.visibility.in_(visibilities)
    if may_receive_import:
        visibility = or_(
            visibility,
            and_(
                SourceRecord.visibility == "Restricted",
                or_(SourceRecord.id.startswith("GITHUB-"), SourceRecord.id.startswith("SLACK-")),
            ),
        )
    stmt = select(SourceRecord.id, SourceRecord.allowed_user_ids, SourceRecord.visibility).where(visibility)
    if user.project_ids is not None:
        stmt = stmt.where(SourceRecord.project_id.in_(user.project_ids))
    if project_id:
        stmt = stmt.where(SourceRecord.project_id == project_id)
    if as_of is not None:
        stmt = stmt.where(SourceRecord.recorded_at <= as_of, SourceRecord.timestamp <= as_of)
    return {
        sid
        for sid, acl, visibility in db.execute(stmt)
        if (acl is None and visibility in visibilities) or (acl is not None and user.id in acl)
    }


def authorized_sources(db, user, as_of=None, project_id=None):
    ids = allowed_source_ids(db, user, as_of, project_id)
    return list(db.scalars(select(SourceRecord).where(SourceRecord.id.in_(ids)).order_by(SourceRecord.id)))


def is_workbook_source(source):
    id_column = WORKBOOK_ID_COLUMNS.get(source.kind)
    original = source.raw.get("original") or {}
    return (
        id_column is not None
        and not original.get("provider")
        and original.get("project_id") == source.project_id
        and original.get(id_column) == source.id
    )
