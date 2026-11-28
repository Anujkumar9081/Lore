"""Run with an isolated test PostgreSQL database; never point at real organizational data."""

import os
import pytest
from sqlalchemy import text
from app.config import Settings
from app.database import make_engine, session_factory
from app.models import User
from app.services.graph import GraphStore, drain_outbox, graph_view


@pytest.mark.integration
def test_postgres_vector_and_neo4j_roundtrip():
    if not os.environ.get("CONTEXT_DATABASE_INTEGRATION"):
        pytest.skip("Set CONTEXT_DATABASE_INTEGRATION=1 against the seeded Compose stack")
    settings = Settings()
    assert settings.database_url.startswith("postgresql") and settings.neo4j_uri
    engine = make_engine(settings.database_url)
    store = GraphStore(settings)
    with session_factory(engine)() as db:
        assert db.scalar(text("SELECT '[1,0,0]'::vector <=> '[1,0,0]'::vector")) == 0
        assert store.ping()
        while (result := drain_outbox(db, store))["synced"]:
            pass
        assert not result.get("error")
        graph = graph_view(db, db.get(User, "demo.staff"), store, entity_id="DEC-DEMO-D2", depth=3)
        assert graph.storage == "neo4j"
        assert any(n["id"] == "DEMO-D2" for n in graph.nodes)
        assert "DEMO-SECRET" not in graph.model_dump_json()
    store.close()
    engine.dispose()
