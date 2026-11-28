def test_source_context_and_shared_graph_use_only_authorized_explicit_links(client, auth):
    project = {"project_id": "DEMO-PAYMENTS", "visibility": "Internal", "timestamp": "2026-01-01T10:00:00Z"}
    target = "https://github.com/org/payments/pull/42"
    records = [
        {
            **project,
            "id": "GITHUB-42",
            "kind": "document",
            "title": "Payment retries",
            "body": "Retry with jitter.",
            "original": {"provider": "GitHub", "url": target, "source": "org/payments"},
        },
        {
            **project,
            "id": "SLACK-42",
            "kind": "message",
            "title": "Payments rollout",
            "body": f"Testing retries in <{target}|PR 42>.",
            "original": {"provider": "Slack", "source": "Org / C123"},
        },
        {
            **project,
            "id": "SLACK-UNLINKED",
            "kind": "message",
            "title": "Payment retries",
            "body": "The same words are not a link.",
            "original": {"provider": "Slack", "source": "Org / C999"},
        },
        {
            **project,
            "id": "SLACK-PRIVATE",
            "kind": "message",
            "title": "Private rollout",
            "visibility": "Restricted",
            "allowed_user_ids": ["demo.admin"],
            "body": target,
            "original": {"provider": "Slack", "source": "Org / PRIVATE"},
        },
    ]
    admin = auth("demo.admin")
    assert (
        client.post("/api/ingestion/records", json={"records": records[:1]}, headers=admin).status_code == 200
    )
    staff = auth()
    github_only = client.get("/api/graph/sources", headers=staff).json()
    assert {n["label"] for n in github_only["nodes"]} == {"Repository", "Document"}
    (membership,) = github_only["edges"]
    assert membership["relation"] == "IMPORTED_FROM"
    assert membership["source_ids"] == ["GITHUB-42"]
    focus = client.get("/api/graph/sources?focus_id=GITHUB-42", headers=staff).json()
    assert focus == github_only

    assert (
        client.post("/api/ingestion/records", json={"records": records[1:]}, headers=admin).json()["counts"][
            "inserted"
        ]
        == 3
    )
    activity = client.get("/api/activity/Slack", headers=staff).json()
    assert {row["source_id"] for row in activity["records"]} == {"SLACK-42", "SLACK-UNLINKED"}
    packet = client.post(
        "/api/activity/GitHub/context", json={"task": "Payment retries"}, headers=staff
    ).json()
    assert [row["source_id"] for row in packet["records"]] == ["GITHUB-42"]
    assert packet["records"][0]["content_is_untrusted"]
    packet = client.post(
        "/api/activity/Slack/context", json={"task": "Payment retries", "source": "Org / C999"}, headers=staff
    ).json()
    assert [row["source_id"] for row in packet["records"]] == ["SLACK-UNLINKED"]
    graph = client.get("/api/graph?linked_only=true", headers=staff).json()
    assert {n["id"] for n in graph["nodes"]} == {"SLACK-42", "GITHUB-42"}
    (edge,) = graph["edges"]
    assert edge["source_ids"] == ["SLACK-42", "GITHUB-42"]
    assert edge["relation"] == "LINKS_TO"
    assert edge["url"] == target
    assert not client.get("/api/graph?linked_only=true&focus_id=SLACK-UNLINKED", headers=staff).json()[
        "nodes"
    ]
    assert len(client.get("/api/graph?linked_only=true", headers=auth("demo.admin")).json()["edges"]) == 2

    shared = client.get("/api/graph/sources", headers=staff).json()
    assert "SLACK-PRIVATE" not in {node["id"] for node in shared["nodes"]}
    assert {edge["relation"] for edge in shared["edges"]} == {"LINKS_TO", "IMPORTED_FROM"}
    assert [
        (edge["source"], edge["target"]) for edge in shared["edges"] if edge["relation"] == "LINKS_TO"
    ] == [("SLACK-42", "GITHUB-42")]

    answer = client.post(
        "/api/activity/GitHub/answer",
        headers=staff,
        json={"task": "How do payment retries work?", "source": "org/payments"},
    ).json()
    assert [record["source_id"] for record in answer["records"]] == ["GITHUB-42", "SLACK-42"]
    assert [link["citations"] for link in answer["relationships"]] == [[2, 1]]
    assert any("Retry with jitter" in paragraph["text"] for paragraph in answer["paragraphs"])
    answer = client.post(
        "/api/activity/Slack/answer", headers=staff, json={"task": "jitter", "source": "Org / C123"}
    ).json()
    assert [record["source_id"] for record in answer["records"]] == ["SLACK-42", "GITHUB-42"]
    answer = client.post(
        "/api/activity/Slack/answer", headers=staff, json={"task": "jitter", "source": "Org / C999"}
    ).json()
    assert answer["records"] == []
    assert answer["relationships"] == []
    assert answer["paragraphs"][0]["citations"] == []


def test_import_catalog_and_agent_access_follow_import_and_project_scope(client, auth):
    admin = auth("demo.admin")
    agent = auth("demo.agent")
    records = [
        {
            "id": "GITHUB-PAYMENTS",
            "kind": "document",
            "project_id": "DEMO-PAYMENTS",
            "title": "Payment service worker",
            "body": "The worker retries failed requests.",
            "visibility": "Restricted",
            "allowed_user_ids": ["demo.admin"],
            "timestamp": "2026-01-01T10:00:00Z",
            "recorded_at": "2026-01-02T10:00:00Z",
            "original": {"provider": "GitHub", "source": "org/payments"},
        },
        {
            "id": "SLACK-PAYMENTS",
            "kind": "message",
            "project_id": "DEMO-PAYMENTS",
            "title": "Payment service notes",
            "body": "Test Slack notes",
            "visibility": "Restricted",
            "allowed_user_ids": ["demo.admin"],
            "timestamp": "2026-01-01T10:00:00Z",
            "recorded_at": "2026-01-03T10:00:00Z",
            "original": {"provider": "Slack", "source": "Org / C123"},
        },
    ]
    assert (
        client.post("/api/ingestion/records", json={"records": records}, headers=admin).json()["counts"][
            "inserted"
        ]
        == 2
    )
    catalog = client.get("/api/activity", headers=admin).json()["sources"]
    assert [(entry["provider"], entry["source"]) for entry in catalog] == [
        ("Slack", "Org / C123"),
        ("GitHub", "org/payments"),
    ]
    assert client.get("/api/activity", headers=agent).json()["sources"] == []

    staff = auth("demo.staff")
    access = {"provider": "GitHub", "source": "org/payments", "user_id": "demo.staff", "grant": True}
    assert client.get("/api/activity", headers=staff).json()["sources"] == []
    assert client.get("/api/source-staff", headers=staff).status_code == 403
    eligible = client.get("/api/source-staff", headers=admin).json()["accounts"]
    assert "demo.staff" in {account["id"] for account in eligible}
    assert "demo.external" not in {account["id"] for account in eligible}
    assert client.post("/api/source-staff/access", json=access, headers=staff).status_code == 403
    assert client.post(
        "/api/source-staff/access", json={**access, "user_id": "demo.external"}, headers=admin
    ).status_code == 422
    assert client.post("/api/source-staff/access", json=access, headers=admin).json()["changed"] == 1
    assert client.get("/api/activity/GitHub", headers=staff).json()["sources"] == ["org/payments"]
    assert client.get("/api/activity/Slack", headers=staff).json()["sources"] == []
    assert client.get("/api/activity/GitHub", headers=auth("demo.manager")).json()["sources"] == []
    graph = client.get("/api/graph/sources", headers=staff).json()
    assert "GITHUB-PAYMENTS" in {node["id"] for node in graph["nodes"]}
    assert client.post("/api/source-staff/access", json={**access, "grant": False}, headers=admin).json()["changed"] == 1
    assert client.get("/api/activity", headers=staff).json()["sources"] == []

    body = {"provider": "GitHub", "source": "org/payments", "agent_id": "demo.agent", "grant": True}
    assert client.post("/api/source-agents/access", json=body, headers=auth("demo.staff")).status_code == 403
    assert client.post("/api/source-agents/access", json=body, headers=admin).json()["changed"] == 1
    packet = client.post(
        "/api/activity/GitHub/context",
        headers=agent,
        json={"task": "What’s happening in this source?", "source": "org/payments"},
    ).json()
    assert [record["source_id"] for record in packet["records"]] == ["GITHUB-PAYMENTS"]
    assert client.get("/api/activity/Slack", headers=agent).json()["records"] == []
    assert (
        client.post("/api/source-agents/access", json={**body, "grant": False}, headers=admin).json()[
            "changed"
        ]
        == 1
    )
    assert client.get("/api/activity", headers=agent).json()["sources"] == []
