from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app


def test_frontend_and_api_share_origin_without_overriding_auth(db, tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text('<!doctype html><title>Lore</title><div id="root"></div>')
    (tmp_path / "assets" / "app.js").write_text('export const app = "Lore";')
    settings = Settings(database_url="sqlite:///:memory:", frontend_dist=str(tmp_path), neo4j_uri="")
    with TestClient(create_app(settings, db.bind)) as client:
        assert "text/html" in client.get("/").headers["content-type"]
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/api/decisions").status_code == 401
        assert client.get("/api/does-not-exist").status_code == 404
        assert "application/json" in client.get("/api/does-not-exist").headers["content-type"]
        assert client.get("/docs").status_code == 200


def test_backend_keeps_metadata_root_without_frontend_build(db, tmp_path):
    settings = Settings(database_url="sqlite:///:memory:", frontend_dist=str(tmp_path), neo4j_uri="")
    with TestClient(create_app(settings, db.bind)) as client:
        assert client.get("/").json()["service"] == "Lore"
