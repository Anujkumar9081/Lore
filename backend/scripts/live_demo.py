"""Replay the requested fictional payment scenario through authenticated HTTP APIs."""

import argparse
import json
import httpx
from app.demo import demo_records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument(
        "--continuity",
        action="store_true",
        help="Mark the fictional owner inactive and reassign responsibility",
    )
    args = parser.parse_args()
    with httpx.Client(base_url=args.api, timeout=30) as client:

        def login(name):
            response = client.post("/api/auth/login", json={"username": name, "password": "ContextDemo!2026"})
            response.raise_for_status()
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        admin, staff, external, agent = [
            login(f"demo.{name}") for name in ["admin", "staff", "external", "agent"]
        ]
        for record in demo_records()[:3]:
            r = client.post("/api/ingestion/records", headers=admin, json={"records": [record.model_dump()]})
            r.raise_for_status()
            print("Ingestion", record.id, r.json()["counts"])
        for question, as_of in [
            ("Why CockroachDB?", None),
            ("What database was approved?", "2026-11-15T12:00:00+05:30"),
        ]:
            r = client.post(
                "/api/knowledge/query",
                headers=staff,
                json={"question": question, "project_id": "DEMO-PAYMENTS", "as_of": as_of},
            )
            r.raise_for_status()
            print(r.json()["resolution_status"], r.json()["answer"])
        denied = client.post(
            "/api/knowledge/query",
            headers=external,
            json={"question": "What is the capacity budget?", "project_id": "DEMO-PAYMENTS"},
        ).json()
        assert denied["resolution_status"] == "ACCESS_DENIED"
        print("Unauthorized request:", denied["answer"])
        context = client.post(
            "/api/context/retrieve",
            headers=agent,
            json={"task": "Modify database architecture", "project_id": "DEMO-PAYMENTS"},
        ).json()
        print("Agent context:", json.dumps(context, indent=2))
        if args.continuity:
            client.patch(
                "/api/employees/DEMO-OWNER", headers=admin, json={"active": False}
            ).raise_for_status()
            print("Continuity report:", client.get("/api/ownership/orphaned", headers=staff).json())
            client.post(
                "/api/ownership/reassign",
                headers=admin,
                json={
                    "entity_id": "DEC-DEMO-D2",
                    "owner_id": "DEMO-NEW-OWNER",
                    "reason": "Fictional demo handover",
                },
            ).raise_for_status()


if __name__ == "__main__":
    main()
