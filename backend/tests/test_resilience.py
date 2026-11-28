from io import BytesIO
from sqlalchemy import select
from app.config import Settings
from app.models import Decision, Employee, GraphEdge, GraphOutbox, SourceRecord, User
from app.schemas import Query, RecordInput, Reassignment
from app.services.graph import drain_outbox
from app.services.ingestion import import_records, check_workbook
from app.services.ownership import reassign
from app.services.resolver import resolve
from app.security import issue_token, token_user
from fastapi import HTTPException
import pytest


def test_graph_failure_is_retriable_and_sql_is_available(db):
    class FailingGraph:
        driver = True

        def write(self, nodes, edges):
            raise ConnectionError("sensitive connection details must not be stored")

    result = drain_outbox(db, FailingGraph())
    assert result["error"] == "ConnectionError"
    for row in db.scalars(select(GraphOutbox)):
        assert row.status == "RETRY"
        assert row.error == "ConnectionError"
    r = resolve(
        db, db.get(User, "demo.staff"), Query(question="Current database?", project_id="DEMO-PAYMENTS")
    )
    assert r.relevant_decisions[0].selected_value == "CockroachDB"


def test_graph_retry_preserves_concurrent_generation(db):
    class RacingGraph:
        driver = True

        def write(self, nodes, edges):
            pending = db.get(GraphOutbox, "DEMO-D2")
            pending.generation += 1
            db.flush()

    drain_outbox(db, RacingGraph())
    assert db.get(GraphOutbox, "DEMO-D2").status == "PENDING"


def test_ambiguous_ingested_identity_preserved_and_reviewed(db, client, auth):
    db.add_all([Employee(id="RA", name="Rahul Sharma"), Employee(id="RB", name="Rahul Shah")])
    db.commit()
    row = {
        "id": "AMBIGUOUS",
        "kind": "document",
        "project_id": "DEMO-PAYMENTS",
        "visibility": "Internal",
        "body": "PostgreSQL suggestion",
        "timestamp": "2026-11-26 09:00:00",
        "status": "UNAPPROVED",
        "author_id": "Rahul",
        "decision": {"topic": "database selection", "selected_value": "PostgreSQL", "owner_id": "Rahul"},
    }
    job = import_records(db, [row])
    assert job.counts["inserted"] == 1
    source = db.get(SourceRecord, "AMBIGUOUS")
    assert source.author_id is None
    assert source.raw["original"]["unresolved_references"]["author_id"] == "Rahul"
    response = client.post(
        "/api/extraction/entity-review",
        headers=auth("demo.admin"),
        json={"alias": "Rahul", "project_id": "DEMO-PAYMENTS", "employee_id": "RA"},
    )
    assert response.status_code == 200
    db.expire_all()
    assert db.get(SourceRecord, "AMBIGUOUS").author_id == "RA"
    assert db.get(Decision, "DEC-AMBIGUOUS").owner_id == "RA"
    assert import_records(db, [row]).counts["duplicates"] == 1


def test_reassigned_task_graph_has_only_new_owner(db):
    reassign(
        db,
        db.get(User, "demo.admin"),
        Reassignment(entity_id="DEMO-T1", owner_id="DEMO-NEW-OWNER", reason="Test handover"),
    )
    links = list(
        db.scalars(
            select(GraphEdge).where(GraphEdge.source_node == "DEMO-T1", GraphEdge.relation == "ASSIGNED_TO")
        )
    )
    assert [link.target_node for link in links] == ["DEMO-NEW-OWNER"]


def test_historical_ownership_excludes_future_reassignment(db):
    reassign(
        db,
        db.get(User, "demo.admin"),
        Reassignment(entity_id="DEC-DEMO-D2", owner_id="DEMO-NEW-OWNER", reason="Test handover"),
    )
    r = resolve(
        db,
        db.get(User, "demo.staff"),
        Query(
            question="Who owns database decisions?",
            project_id="DEMO-PAYMENTS",
            as_of="2026-11-26T12:00:00+05:30",
        ),
    )
    assert r.relevant_decisions[0].owner_id == "DEMO-OWNER"
    assert "Mira" not in r.model_dump_json()


def test_acl_change_revokes_every_interface_immediately(client, auth):
    response = client.patch(
        "/api/sources/DEMO-D2/access",
        headers=auth("demo.admin"),
        json={"visibility": "Restricted", "reason": "Restrict the revised record"},
    )
    assert response.status_code == 200
    for path in [
        "/api/decisions/DEC-DEMO-D2",
        "/api/decisions/DEC-DEMO-D2/evidence",
        "/api/graph/entity/DEMO-D2",
    ]:
        assert client.get(path, headers=auth()).status_code == 404
    packet = client.post(
        "/api/context/retrieve",
        headers=auth("demo.agent"),
        json={"task": "Modify database architecture", "project_id": "DEMO-PAYMENTS"},
    )
    assert "CockroachDB" not in packet.text


def test_production_rejects_previously_seeded_demo_token(db):
    settings = Settings(
        environment="production",
        demo_mode=False,
        jwt_secret="a-different-production-secret-that-is-long-enough",
        database_url="postgresql+psycopg://unused",
        neo4j_uri="bolt://unused",
    )
    token = issue_token(db.get(User, "demo.staff"), settings)
    with pytest.raises(HTTPException) as error:
        token_user(db, token, settings)
    assert error.value.status_code == 401


def test_malformed_workbook_and_unknown_visibility_fail_closed(db):
    with pytest.raises(ValueError):
        check_workbook(BytesIO(b"not a zip"))
    row = RecordInput(
        id="UNKNOWN-ACL",
        kind="document",
        project_id="DEMO-PAYMENTS",
        body="Secret text",
        status="APPROVED",
        visibility="NeverGranted",
        timestamp="2026-11-20 09:00:00",
        decision={
            "topic": "database selection",
            "selected_value": "Secret text",
            "approved_by": "DEMO-APPROVER",
        },
    )
    import_records(db, [row])
    r = resolve(
        db, db.get(User, "demo.admin"), Query(question="Current database?", project_id="DEMO-PAYMENTS")
    )
    assert "UNKNOWN-ACL" not in r.model_dump_json()
