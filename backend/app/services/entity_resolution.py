import re
from sqlalchemy import select
from app.models import Employee, EntityCorrection, ProjectMembership


def normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def resolve_employee(db, reference: str, project_id: str | None = None) -> dict:
    if employee := db.get(Employee, reference):
        return {"employee_id": employee.id, "method": "exact_id", "candidates": [employee.id]}
    name = normalize(reference)
    if project_id and (correction := db.get(EntityCorrection, (name, project_id))):
        return {
            "employee_id": correction.employee_id,
            "method": "reviewed",
            "candidates": [correction.employee_id],
        }
    people = db.scalars(select(Employee)).all()
    exact = [p.id for p in people if name in [normalize(p.name), *map(normalize, p.aliases)]]
    if len(exact) == 1:
        return {"employee_id": exact[0], "method": "exact_name_or_alias", "candidates": exact}
    candidates = exact or [
        p.id
        for p in people
        if normalize(p.name).startswith(name + " ")
        or (
            len(name.split()) == 2
            and len(name.split()[0]) == 1
            and normalize(p.name).startswith(name[0])
            and normalize(p.name).endswith(name.split()[-1])
        )
    ]
    if project_id and len(candidates) > 1:
        members = set(
            db.scalars(
                select(ProjectMembership.employee_id).where(ProjectMembership.project_id == project_id)
            )
        )
        scoped = [pid for pid in candidates if pid in members]
        if len(scoped) == 1:
            return {"employee_id": scoped[0], "method": "explicit_membership", "candidates": scoped}
    return {
        "employee_id": candidates[0] if len(candidates) == 1 else None,
        "method": "unique_partial" if len(candidates) == 1 else "unresolved",
        "candidates": candidates,
    }
