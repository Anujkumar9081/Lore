from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.database import Base, make_engine, session_factory
from app.demo import seed_demo
from app.main import create_app
from app.models import User
from app.security import issue_token
from app.services.ingestion import import_workbook


@pytest.fixture
def db():
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with session_factory(engine)() as session:
        seed_demo(session)
        yield session
    engine.dispose()


@pytest.fixture
def settings():
    return Settings(database_url="sqlite:///:memory:", neo4j_uri="", demo_mode=True)


@pytest.fixture
def client(db, settings):
    with TestClient(create_app(settings, db.bind)) as client:
        yield client


@pytest.fixture
def auth(db, settings):
    def headers(username="demo.staff"):
        return {"Authorization": "Bearer " + issue_token(db.get(User, username), settings)}

    return headers


@pytest.fixture(scope="session")
def official_db(tmp_path_factory):
    path = Path(__file__).parents[1] / "datasets/PS01_Missing_Context.xlsx"
    if not path.exists():
        pytest.skip("Mount the released participant workbook to run official-data tests")
    engine = make_engine("sqlite:///" + str(tmp_path_factory.mktemp("official") / "official.db"))
    Base.metadata.create_all(engine)
    with session_factory(engine)() as db:
        seed_demo(db)
        job = import_workbook(db, path)
        assert job.counts == {"inserted": 670, "duplicates": 0, "rejected": 0}
        yield db
    engine.dispose()
