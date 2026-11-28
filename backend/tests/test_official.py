from pathlib import Path
import json
import pytest
from sqlalchemy import select
from app.models import GraphEdge, SourceRecord, User
from app.schemas import Query
from app.services.graph import graph_view
from app.services.ingestion import import_workbook
from app.services.resolver import resolve

CASES = json.loads((Path(__file__).parent / "fixtures/practice_labels.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
@pytest.mark.parametrize("workbook_only", [False, True], ids=["all-sources", "workbook"])
def test_practice_questions(official_db, case, workbook_only):
    user = official_db.get(User, "demo.external" if case.get("denied") else "demo.staff")
    result = resolve(
        official_db,
        user,
        Query(
            question=case["question"],
            project_id=case["project_id"],
            as_of=case["as_of"],
            workbook_only=workbook_only,
        ),
    )
    if case.get("denied"):
        assert result.resolution_status == "ACCESS_DENIED"
        assert not result.evidence
    else:
        assert result.resolution_status == "SUPPORTED"
        assert [d.selected_value for d in result.relevant_decisions] == [case["value"]]
        assert set(result.relevant_decisions[0].source_ids) == set(case["source_ids"])
        assert case["rationale"] in result.answer


def test_workbook_scope_excludes_the_independent_payment_demo(official_db):
    user = official_db.get(User, "demo.staff")
    result = resolve(
        official_db,
        user,
        Query(question="Why did the payment service select CockroachDB?", project_id="DEMO-PAYMENTS", workbook_only=True),
    )
    assert not result.evidence
    assert not result.relevant_decisions
    assert not graph_view(official_db, user, None, project_id="DEMO-PAYMENTS", workbook_only=True).nodes


def test_workbook_graph_links_decisions_to_source_evidence(official_db):
    user = official_db.get(User, "demo.staff")
    graph = graph_view(official_db, user, None, project_id="P001", workbook_only=True)
    assert any(node["label"] == "Decision" and "Tuesday 10:00" in node["name"] for node in graph.nodes)
    assert any(edge["relation"] == "SUPERSEDES" for edge in graph.edges)
    assert any(edge["relation"] == "SUPPORTED_BY" and "D003" in edge["source_ids"] for edge in graph.edges)
    neighborhood = graph_view(official_db, user, None, project_id="P001", entity_id="D003", workbook_only=True)
    assert any(node["id"] == "D003" for node in neighborhood.nodes)
    assert neighborhood.edges


@pytest.mark.parametrize(
    "pid,at,value,source",
    [
        ("P001", "2026-08-06 12:00:00", "Friday 18:00", "D002"),
        ("P002", "2026-08-09 12:00:00", "30 days", "D007"),
        ("P014", "2026-09-14 12:00:00", "2 retries", "D067"),
        ("P019", "2026-09-29 12:00:00", "West region", "D092"),
    ],
)
def test_independent_historical_inputs(official_db, pid, at, value, source):
    result = resolve(
        official_db,
        official_db.get(User, "demo.staff"),
        Query(question="What was approved?", project_id=pid, as_of=at),
    )
    assert result.relevant_decisions[0].selected_value == value
    assert result.relevant_decisions[0].source_ids == [source]


def test_official_reimport_preserves_counts(official_db):
    before = len(official_db.scalars(select(SourceRecord)).all())
    edges = len(official_db.scalars(select(GraphEdge)).all())
    job = import_workbook(official_db, Path(__file__).parents[1] / "datasets/PS01_Missing_Context.xlsx")
    assert job.counts == {"inserted": 0, "duplicates": 670, "rejected": 0}
    assert len(official_db.scalars(select(SourceRecord)).all()) == before
    assert len(official_db.scalars(select(GraphEdge)).all()) == edges


def test_unseen_projects_and_restricted_manager(official_db):
    for pid, value in [
        ("P016", "50 accounts"),
        ("P017", "security manager"),
        ("P018", "JSON"),
        ("P019", "South region"),
        ("P020", "read-only mode"),
    ]:
        result = resolve(
            official_db,
            official_db.get(User, "demo.manager"),
            Query(question="What is currently approved?", project_id=pid),
        )
        assert result.relevant_decisions[0].selected_value == value
