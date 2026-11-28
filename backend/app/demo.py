from sqlalchemy import select
from app.models import AccessPolicy, Employee, Project, Role, User
from app.schemas import RecordInput
from app.security import passwords
from app.services.ingestion import import_records

DEMO_PASSWORD = "ContextDemo!2026"


def seed_identities(db):
    for role, visibilities in {
        "External": [],
        "Staff": ["Internal"],
        "Manager": ["Internal", "Restricted"],
    }.items():
        if not db.get(Role, role):
            db.add(Role(name=role))
            db.flush()
        for visibility in visibilities:
            if not db.get(AccessPolicy, f"{role}:{visibility}"):
                db.add(AccessPolicy(id=f"{role}:{visibility}", role=role, visibility=visibility))
    for pid, name in [
        ("DEMO-OWNER", "Asha Rao (fictional)"),
        ("DEMO-APPROVER", "Dev Sen (fictional)"),
        ("DEMO-NEW-OWNER", "Mira Das (fictional)"),
    ]:
        if not db.get(Employee, pid):
            db.add(Employee(id=pid, name=name, team="Demo Payments", role="Demo"))
    if not db.get(Project, "DEMO-PAYMENTS"):
        db.add(
            Project(
                id="DEMO-PAYMENTS",
                name="Demo Payment Service",
                aliases=["payment service", "payments demo"],
                approval_policy="explicit_approver",
                authorized_approvers=["DEMO-APPROVER"],
            )
        )
    db.flush()
    for username, role, admin, agent in [
        ("demo.staff", "Staff", False, False),
        ("demo.manager", "Manager", False, False),
        ("demo.external", "External", False, False),
        ("demo.admin", "Manager", True, False),
        ("demo.agent", "Staff", False, True),
        ("demo.external-agent", "External", False, True),
    ]:
        if not db.scalar(select(User).where(User.username == username)):
            db.add(
                User(
                    id=username,
                    username=username,
                    password_hash=passwords.hash(DEMO_PASSWORD),
                    viewer_role=role,
                    is_admin=admin,
                    is_agent=agent,
                    is_demo=True,
                    scopes=["context:read"] if agent else ["knowledge:read", "context:read"],
                    project_ids=["DEMO-PAYMENTS"] if agent else None,
                )
            )
    db.commit()


def demo_records():
    common = {
        "kind": "document",
        "project_id": "DEMO-PAYMENTS",
        "visibility": "Internal",
        "author_id": "DEMO-OWNER",
    }
    return [
        RecordInput(
            **common,
            id="DEMO-D1",
            title="Fictional initial database decision",
            status="APPROVED",
            timestamp="2026-11-01T09:00:00+05:30",
            body="PostgreSQL selected for the initial single-region pilot.",
            decision={
                "topic": "database selection",
                "selected_value": "PostgreSQL",
                "rationale": "Initial single-region pilot",
                "owner_id": "DEMO-OWNER",
                "approved_by": "DEMO-APPROVER",
            },
        ),
        RecordInput(
            **common,
            id="DEMO-D2",
            title="Fictional approved multi-region migration",
            status="APPROVED",
            timestamp="2026-11-20T09:00:00+05:30",
            body="CockroachDB approved for multi-region requirements. Maintain multi-region replication.",
            decision={
                "topic": "database selection",
                "selected_value": "CockroachDB",
                "rationale": "Multi-region requirements",
                "owner_id": "DEMO-OWNER",
                "approved_by": "DEMO-APPROVER",
                "supersedes_decision_id": "DEC-DEMO-D1",
                "constraints": ["Maintain multi-region replication"],
                "alternatives": ["PostgreSQL"],
            },
        ),
        RecordInput(
            **common,
            id="DEMO-D3",
            title="Fictional unapproved rollback suggestion",
            status="UNAPPROVED",
            timestamp="2026-11-25T09:00:00+05:30",
            body="Proposal: return to PostgreSQL. This suggestion has not been approved.",
            decision={
                "topic": "database selection",
                "selected_value": "PostgreSQL",
                "owner_id": "DEMO-OWNER",
            },
        ),
        RecordInput(
            id="DEMO-T1",
            kind="task",
            project_id="DEMO-PAYMENTS",
            title="Validate cross-region failover",
            visibility="Internal",
            owner_id="DEMO-OWNER",
            status="OPEN",
            source_doc="DEMO-D2",
            timestamp="2026-11-21T09:00:00+05:30",
            due_date="2026-12-01",
        ),
        RecordInput(
            id="DEMO-SECRET",
            kind="document",
            project_id="DEMO-PAYMENTS",
            title="Fictional restricted capacity budget",
            visibility="Restricted",
            status="APPROVED",
            timestamp="2026-11-21T09:00:00+05:30",
            body="Private capacity budget is 123456 demo credits.",
            decision={
                "topic": "capacity budget",
                "selected_value": "123456 demo credits",
                "rationale": "Fictional capacity planning",
                "approved_by": "DEMO-APPROVER",
            },
        ),
    ]


def seed_demo(db):
    seed_identities(db)
    return import_records(db, demo_records())
