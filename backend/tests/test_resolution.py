from sqlalchemy import select
from app.demo import demo_records
from app.models import Decision, Employee, GraphEdge, GraphOutbox, SourceRecord, User
from app.schemas import ContextQuery, Query, RecordInput, Reassignment
from app.services.context import retrieve_context
from app.services.entity_resolution import resolve_employee
from app.services.graph import GraphStore, graph_view
from app.services.ingestion import import_records
from app.services.ownership import orphaned, reassign
from app.services.resolver import resolve
from app.timeutils import instant


def ask(db, question="Why was CockroachDB selected?", user="demo.staff", **kwargs):
    return resolve(db, db.get(User, user), Query(question=question, project_id="DEMO-PAYMENTS", **kwargs))


def event(id, value, timestamp, status="APPROVED", **fields):
    return RecordInput(
        id=id,
        kind="document",
        project_id="DEMO-PAYMENTS",
        title="Independent synthetic test record",
        body=f"{value} for testing.",
        visibility="Internal",
        status=status,
        timestamp=timestamp,
        decision={
            "topic": "database selection",
            "selected_value": value,
            "approved_by": "DEMO-APPROVER",
            **fields,
        },
    )


def test_current_approved_ignores_later_unapproved(db):
    r = ask(db)
    assert r.resolution_status == "SUPPORTED"
    assert [d.selected_value for d in r.relevant_decisions] == ["CockroachDB"]
    assert "Multi-region requirements" in r.answer
    assert any(c["kind"] == "APPROVED_VS_PROPOSAL" for c in r.authorized_conflicts)


def test_historical_query_has_no_future_evidence_or_validity(db):
    r = ask(db, question="What database was approved?", as_of="2026-11-15T12:00:00+05:30")
    assert r.relevant_decisions[0].selected_value == "PostgreSQL"
    assert r.relevant_decisions[0].valid_to is None
    assert "CockroachDB" not in r.model_dump_json()
    assert "DEMO-D2" not in r.model_dump_json()


def test_explicit_supersession_preserves_old_record(db):
    r = ask(db)
    original = next(d for d in r.decision_history if d.decision_id == "DEC-DEMO-D1")
    assert original.status == "SUPERSEDED"
    assert original.valid_to == "2026-11-20T03:30:00+00:00"
    assert original.rationale == "Initial single-region pilot"
    assert db.get(Decision, original.decision_id).approval_status == "APPROVED"


def test_contradictory_approved_is_unresolved(db):
    import_records(db, [event("NEW-CONFLICT", "YugabyteDB", "2026-11-26T09:00:00+05:30")])
    r = ask(db)
    assert r.resolution_status == "UNRESOLVED_CONFLICT"
    assert {d.selected_value for d in r.relevant_decisions} == {"CockroachDB", "YugabyteDB"}


def test_approver_authority_separate_from_extraction(db):
    row = event("WRONG-APPROVER", "SQLite", "2026-11-26T09:00:00+05:30", supersedes_decision_id="DEC-DEMO-D2")
    row.decision.approved_by = "DEMO-OWNER"
    import_records(db, [row])
    r = ask(db)
    assert r.relevant_decisions[0].selected_value == "CockroachDB"
    assert any(d.status == "UNVERIFIED_APPROVAL" for d in r.decision_history)


def test_unauthorized_project_indistinguishable_from_nonexistent(db):
    denied = ask(db, user="demo.external")
    absent = resolve(
        db, db.get(User, "demo.external"), Query(question="Anything?", project_id="DOES-NOT-EXIST")
    )
    assert denied.model_dump() == absent.model_dump()
    assert denied.resolution_status == "ACCESS_DENIED"
    assert not denied.evidence


def test_missing_evidence_does_not_fabricate(db):
    d = db.get(Decision, "DEC-DEMO-D2")
    d.selected_value = "fabricated value unsupported by source"
    db.commit()
    r = ask(db)
    assert "fabricated value" not in r.model_dump_json()
    assert not any(v.decision_id == d.id for v in r.relevant_decisions)


def test_ownership_extraction_and_inactive_report(db):
    r = ask(db)
    assert r.relevant_decisions[0].owner_id == "DEMO-OWNER"
    db.get(Employee, "DEMO-OWNER").active = False
    db.commit()
    gaps = orphaned(db, db.get(User, "demo.staff"))
    assert {g["entity_id"] for g in gaps} >= {"DEC-DEMO-D2", "DEMO-T1"}


def test_ambiguous_names_remain_unresolved(db):
    db.add_all([Employee(id="EMP-A", name="Rahul Sharma"), Employee(id="EMP-B", name="Rahul Shah")])
    db.commit()
    assert resolve_employee(db, "Rahul")["employee_id"] is None
    assert resolve_employee(db, "Rahul Sharma")["employee_id"] == "EMP-A"
    assert resolve_employee(db, "R. Sharma")["employee_id"] == "EMP-A"


def test_incremental_graph_update_and_idempotency(db):
    records_before = len(db.scalars(select(SourceRecord)).all())
    edge_count = len(db.scalars(select(GraphEdge)).all())
    job = import_records(db, demo_records())
    assert job.counts["duplicates"] == len(demo_records())
    assert len(db.scalars(select(SourceRecord)).all()) == records_before
    assert len(db.scalars(select(GraphEdge)).all()) == edge_count
    import_records(
        db,
        [event("NEW-UPDATE", "Spanner", "2026-11-27T09:00:00+05:30", supersedes_decision_id="DEC-DEMO-D2")],
    )
    assert ask(db, question="What is the current database?").relevant_decisions[0].selected_value == "Spanner"
    assert db.get(GraphOutbox, "NEW-UPDATE").status == "PENDING"


def test_context_schema_limits_and_restricted_leakage(db, settings):
    user = db.get(User, "demo.agent")
    packet = retrieve_context(
        db, user, ContextQuery(task="Modify database architecture", project_id="DEMO-PAYMENTS"), settings
    )
    assert packet.current_decisions[0].selected_value == "CockroachDB"
    assert packet.constraints == ["Maintain multi-region replication"]
    assert "123456" not in packet.model_dump_json()
    assert "DEMO-SECRET" not in packet.model_dump_json()
    assert packet.content_is_untrusted
    small = retrieve_context(
        db,
        user,
        ContextQuery(
            task="Modify database architecture", project_id="DEMO-PAYMENTS", max_bytes=2048, context_limit=1
        ),
        settings,
    )
    assert len(small.model_dump_json().encode()) <= 2048
    assert small.truncated
    returned = {e.source_id for e in small.evidence}
    assert all(set(d.source_ids) <= returned for d in small.current_decisions)


def test_graph_no_indirect_restricted_content_and_cycles_terminate(db, settings):
    graph = GraphStore(settings)
    result = graph_view(db, db.get(User, "demo.staff"), graph, entity_id="DEMO-PAYMENTS", depth=3, limit=50)
    assert "123456" not in result.model_dump_json()
    assert "DEMO-SECRET" not in result.model_dump_json()
    assert len(result.nodes) <= 50
    db.get(Decision, "DEC-DEMO-D1").supersedes_decision_id = "DEC-DEMO-D2"
    db.commit()
    r = ask(db)
    assert r.resolution_status == "UNRESOLVED_CONFLICT"
    assert any("Cyclic" in u for u in r.uncertainty)


def test_restricted_supersession_cannot_invalidate_visible_decision(db):
    row = event(
        "HIDDEN-REVISION",
        "SECRET-DATABASE",
        "2026-11-27T09:00:00+05:30",
        supersedes_decision_id="DEC-DEMO-D2",
    )
    row.visibility = "Restricted"
    import_records(db, [row])
    r = ask(db)
    assert r.relevant_decisions[0].selected_value == "CockroachDB"
    assert r.relevant_decisions[0].valid_to is None
    assert "SECRET-DATABASE" not in r.model_dump_json()


def test_late_recorded_fact_not_available_in_past(db):
    row = event("LATE", "Spanner", "2026-11-10T09:00:00+05:30")
    row.recorded_at = "2026-11-27T09:00:00+05:30"
    import_records(db, [row])
    r = ask(db, question="What database?", as_of="2026-11-15T12:00:00+05:30")
    assert "Spanner" not in r.model_dump_json()


def test_revocation_no_automatic_resurrection(db):
    import_records(
        db,
        [
            event(
                "REVOCATION",
                "CockroachDB",
                "2026-11-27T09:00:00+05:30",
                status="REVOKED",
                revokes_decision_id="DEC-DEMO-D2",
            )
        ],
    )
    r = ask(db)
    assert r.resolution_status == "INSUFFICIENT_EVIDENCE"
    assert not r.relevant_decisions
    assert any(d.status == "REVOKED" and d.decision_id == "DEC-DEMO-D2" for d in r.decision_history)


def test_out_of_order_records_reconcile(db):
    newer = event("OUT-NEW", "Spanner", "2026-11-27T09:00:00+05:30", supersedes_decision_id="DEC-OUT-OLD")
    older = event("OUT-OLD", "MariaDB", "2026-11-26T09:00:00+05:30", supersedes_decision_id="DEC-DEMO-D2")
    import_records(db, [newer])
    import_records(db, [older])
    r = ask(db, question="Current database?")
    assert [d.selected_value for d in r.relevant_decisions] == ["Spanner"]


def test_correction_requires_new_id_and_preserves_raw(db):
    row = demo_records()[0]
    row.body = "Changed source contents"
    job = import_records(db, [row])
    assert job.counts["rejected"] == 1
    assert db.get(SourceRecord, row.id).body != row.body


def test_reassignment_audited_and_survives_reimport(db):
    reassign(
        db,
        db.get(User, "demo.admin"),
        Reassignment(entity_id="DEC-DEMO-D2", owner_id="DEMO-NEW-OWNER", reason="Approved handover"),
    )
    import_records(
        db, [event("ANOTHER-PROPOSAL", "SQLite", "2026-11-27T09:00:00+05:30", status="UNAPPROVED")]
    )
    assert db.get(Decision, "DEC-DEMO-D2").owner_id == "DEMO-NEW-OWNER"


def test_unknown_and_ambiguous_date(db):
    assert ask(db, question="What is our quantum banana policy?").resolution_status == "NO_RELEVANT_CONTEXT"
    r = ask(db, question="What was the database on November 15?")
    assert r.resolution_status == "INSUFFICIENT_EVIDENCE"
    assert not r.evidence


def test_record_acl_and_agent_project_scope(db, settings):
    source = db.get(SourceRecord, "DEMO-D2")
    source.allowed_user_ids = ["demo.manager"]
    db.commit()
    packet = retrieve_context(
        db,
        db.get(User, "demo.agent"),
        ContextQuery(task="Modify database", project_id="DEMO-PAYMENTS"),
        settings,
    )
    assert "CockroachDB" not in packet.model_dump_json()
    assert "DEMO-D2" not in packet.model_dump_json()


def test_future_effective_decision_not_current(db):
    row = event(
        "FUTURE",
        "Spanner",
        "2026-11-27T09:00:00+05:30",
        valid_from="2026-12-15T09:00:00+05:30",
        supersedes_decision_id="DEC-DEMO-D2",
    )
    import_records(db, [row])
    r = ask(db)
    assert r.relevant_decisions[0].selected_value == "CockroachDB"


def test_approval_timestamp_blocks_early_authority(db):
    row = event(
        "LATE-APPROVAL", "Spanner", "2026-11-10T09:00:00+05:30", approved_at="2026-11-27T09:00:00+05:30"
    )
    import_records(db, [row])
    r = ask(db, question="Current database?", as_of="2026-11-15T09:00:00+05:30")
    assert r.relevant_decisions[0].selected_value == "PostgreSQL"


def test_source_timestamp_ist_conversion():
    assert instant("2026-08-08 09:00:00").isoformat() == "2026-08-08T03:30:00"


def test_missing_ownership_not_inferred_from_author(official_db):
    d = official_db.get(Decision, "DEC-D003")
    assert d.owner_id is None
    assert d.approved_by is None


def test_readable_ownership_approval_and_tasks(db):
    assert "Asha Rao" in ask(db, question="Who owns the database decision?").answer
    assert "Dev Sen" in ask(db, question="Who approved the database selection?").answer
    assert "Validate cross-region failover" in ask(db, question="What pending tasks need attention?").answer


def test_readable_unknown_approver(official_db):
    result = resolve(
        official_db,
        official_db.get(User, "demo.staff"),
        Query(question="Who approved the release window?", project_id="P001"),
    )
    assert result.resolution_status == "PARTIALLY_SUPPORTED"
    assert "does not identify the approver" in result.answer
