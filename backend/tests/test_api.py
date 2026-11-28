import io
from pydantic import ValidationError
import pytest
from app.config import Settings
from app.models import User


def test_starts_without_api_keys_and_openapi(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    schema = client.get("/openapi.json").json()
    assert "/api/context/retrieve" in schema["paths"]


def test_authentication_and_safe_errors(client, auth):
    assert client.get("/api/decisions").status_code == 401
    assert client.get("/api/decisions", headers={"Authorization": "Bearer garbage"}).status_code == 401
    response = client.post("/api/auth/login", json={"username": "demo.staff", "password": "ContextDemo!2026"})
    assert response.status_code == 200
    assert client.get("/api/auth/me", headers=auth()).json()["viewer_role"] == "Staff"
    bad = client.post("/api/knowledge/query", headers=auth(), json={"question": "secret", "role": "Manager"})
    assert bad.status_code == 422
    assert "secret" not in bad.text


@pytest.mark.parametrize(
    "path",
    [
        "/api/decisions/DEC-DEMO-SECRET",
        "/api/decisions/DEC-DEMO-SECRET/history",
        "/api/decisions/DEC-DEMO-SECRET/evidence",
        "/api/graph/entity/DEMO-SECRET",
    ],
)
def test_hidden_resource_paths_return_generic_404(client, auth, path):
    response = client.get(path, headers=auth())
    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Resource not found"
    assert "123456" not in response.text


def test_role_cannot_escalate_and_agent_has_read_scopes(client, auth):
    assert client.post("/api/ingestion/records", headers=auth(), json={"records": []}).status_code == 403
    assert client.get("/api/graph", headers=auth("demo.agent")).status_code == 403
    assert client.get("/api/evaluation/results", headers=auth()).status_code == 403
    assert client.get("/api/ingestion/jobs/unknown", headers=auth()).status_code == 403


def test_api_query_and_context_share_resolution(client, auth):
    q = client.post(
        "/api/knowledge/query",
        headers=auth(),
        json={"question": "Why CockroachDB?", "project_id": "DEMO-PAYMENTS"},
    ).json()
    c = client.post(
        "/api/context/retrieve",
        headers=auth("demo.agent"),
        json={"task": "Modify database architecture", "project_id": "DEMO-PAYMENTS"},
    ).json()
    assert q["relevant_decisions"][0]["decision_id"] == c["current_decisions"][0]["decision_id"]
    assert c["resolution_status"] == "SUPPORTED"


def test_upload_validation_and_pagination(client, auth):
    r = client.post(
        "/api/ingestion/upload",
        headers=auth("demo.admin"),
        files={"file": ("bad.xlsx", io.BytesIO(b"not a workbook"), "application/octet-stream")},
    )
    assert r.status_code == 422
    r = client.get("/api/decisions?limit=1&include_history=true", headers=auth())
    assert len(r.json()["items"]) == 1
    assert r.json()["total"] >= 3
    assert client.get("/api/decisions?limit=1000000", headers=auth()).status_code == 422


def test_inactive_user_token_revoked(client, auth, db):
    headers = auth()
    db.get(User, "demo.staff").active = False
    db.commit()
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_production_rejects_demo_defaults():
    with pytest.raises(ValidationError):
        Settings(environment="production")
