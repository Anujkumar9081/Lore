import re
from urllib.parse import parse_qs, urlsplit

from app.models import SourceRecord
from app.services import connections


def test_github_import_preserves_privacy_and_dedupes(client, db, auth, monkeypatch):
    def provider(provider, path, **kwargs):
        assert provider == "GitHub"
        assert kwargs["token"] == "github_pat_test"
        if path.endswith("/issues"):
            return [
                {
                    "number": 3,
                    "title": "Invoice runner retry behavior",
                    "body": "Retry the invoice with jitter.",
                    "updated_at": "2026-01-01T00:00:00Z",
                }
            ]
        if path.endswith("/pulls"):
            return []
        return {"id": 2, "full_name": "org/invoices"}

    monkeypatch.setattr(connections, "provider_json", provider)
    url = "/api/connections/github/import"
    body = {
        "url": "https://github.com/org/invoices",
        "project_id": "DEMO-PAYMENTS",
        "token": "github_pat_test",
    }
    assert client.post(url, json=body, headers=auth("demo.staff")).status_code == 403
    assert (
        client.post(
            url, json={**body, "url": "https://github.com.evil.test/org/invoices"}, headers=auth("demo.admin")
        ).status_code
        == 422
    )
    response = client.post(url, json=body, headers=auth("demo.admin"))
    assert response.json()["counts"]["inserted"] == 1
    assert "github_pat_test" not in response.text
    assert client.post(url, json=body, headers=auth("demo.admin")).json()["counts"]["duplicates"] == 1
    record = db.query(SourceRecord).filter(SourceRecord.id.like("GITHUB-%")).one()
    assert record.status == "UNAPPROVED"
    assert record.allowed_user_ids == ["demo.admin"]
    assert "github_pat_test" not in str(record.raw)
    for username in ("demo.staff", "demo.manager"):
        graph = client.get("/api/projects/DEMO-PAYMENTS/graph", headers=auth(username)).json()
        assert record.id not in {node["id"] for node in graph["nodes"]}
    graph = client.get("/api/projects/DEMO-PAYMENTS/graph", headers=auth("demo.admin")).json()
    assert record.id in {node["id"] for node in graph["nodes"]}


def test_slack_oauth_state_is_single_use_and_imports_channel(client, auth, monkeypatch):
    settings = client.app.state.settings
    settings.slack_client_id = "test-id"
    settings.slack_client_secret = type(settings.slack_client_secret)("test-secret")
    settings.slack_redirect_uri = "https://lore.example/api/connections/slack/callback"
    headers = auth("demo.admin")
    start = client.post("/api/connections/slack/authorize", headers=headers).json()
    query = parse_qs(urlsplit(start["url"]).query)
    assert "test-secret" not in start["url"]
    assert re.fullmatch(r"[A-Za-z0-9_-]+", query["state"][0])

    def provider(provider, path, **kwargs):
        assert provider == "Slack"
        if path == "/oauth.v2.access":
            assert kwargs["auth"] == ("test-id", "test-secret")
            return {
                "token_type": "bot",
                "access_token": "xoxb-test",
                "team": {"id": "T123", "name": "Test workspace"},
            }
        assert path == "/conversations.history"
        assert kwargs["token"] == "xoxb-test"
        return {
            "messages": [{"type": "message", "ts": "1767225600.123456", "text": "Invoice retry uses jitter."}]
        }

    monkeypatch.setattr(connections, "provider_json", provider)
    callback = "/api/connections/slack/callback"
    assert client.get(callback, params={"state": "invalid", "code": "test"}).status_code == 400
    params = {"state": query["state"][0], "code": "test"}
    assert client.get(callback, params=params).status_code == 200
    assert client.get(callback, params=params).status_code == 400
    status = client.get("/api/connections/slack", headers=headers).json()
    assert status["workspace"] == "Test workspace"
    assert "xoxb-test" not in str(status)
    body = {"project_id": "DEMO-PAYMENTS", "channel": "C0123456789"}
    assert (
        client.post("/api/connections/slack/import", json=body, headers=headers).json()["counts"]["inserted"]
        == 1
    )
    client.post("/api/connections/slack/disconnect", headers=headers)
    assert client.post("/api/connections/slack/import", json=body, headers=headers).status_code == 422


def test_public_repository_with_no_discussions_imports_readme(client, auth, monkeypatch):
    def provider(provider, path, **kwargs):
        if path.endswith(("/issues", "/pulls")):
            return []
        if path.endswith("/readme"):
            return {"sha": "abc", "encoding": "base64", "content": "TG9yZSBkb2N1bWVudGF0aW9u"}
        return {
            "id": 2,
            "full_name": "org/lore",
            "private": False,
            "created_at": "2026-01-01T00:00:00Z",
        }

    monkeypatch.setattr(connections, "provider_json", provider)
    url = "/api/connections/github/import"
    body = {"url": "https://github.com/org/lore", "project_id": "DEMO-PAYMENTS"}
    headers = auth("demo.admin")
    assert client.post(url, json=body, headers=headers).json()["counts"]["inserted"] == 1
    assert client.post(url, json=body, headers=headers).json()["counts"]["duplicates"] == 1
    result = client.post(
        "/api/knowledge/query",
        json={"question": "Lore documentation", "project_id": "DEMO-PAYMENTS"},
        headers=headers,
    ).json()
    assert any(item["source_url"] == "https://github.com/org/lore#readme" for item in result["evidence"])
