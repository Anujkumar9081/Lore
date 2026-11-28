"""A real MCP ClientSession talking to the stdio server and authenticated REST API."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def unpack(result):
    if result.isError:
        raise AssertionError("MCP tool returned an error: " + str(result.content))
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(next(c.text for c in result.content if c.type == "text"))


async def probe(base_url="http://127.0.0.1:8000", username="demo.agent", password="ContextDemo!2026"):
    async with httpx.AsyncClient(base_url=base_url, timeout=30) as client:
        login = await client.post("/api/auth/login", json={"username": username, "password": password})
        login.raise_for_status()
        token = login.json()["access_token"]
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server"],
        cwd=str(Path(__file__).parents[1]),
        env={**os.environ, "CONTEXT_API_URL": base_url, "CONTEXT_API_TOKEN": token},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            available = await session.list_tools()
            expected = {"get_organizational_context", "get_decision_history", "get_decision_evidence"}
            assert expected == {tool.name for tool in available.tools}
            context = unpack(
                await session.call_tool(
                    "get_organizational_context",
                    {
                        "task": "Modify the payment service database architecture",
                        "project_id": "DEMO-PAYMENTS",
                        "context_limit": 10,
                    },
                )
            )
            assert context["current_decisions"][0]["selected_value"] == "CockroachDB"
            assert "Maintain multi-region replication" in context["constraints"]
            assert "DEMO-SECRET" not in json.dumps(context)
            history = unpack(
                await session.call_tool(
                    "get_decision_history", {"topic": "database selection", "project_id": "DEMO-PAYMENTS"}
                )
            )
            assert any(d["selected_value"] == "PostgreSQL" for d in history["decisions"])
            assert any(e["source_id"] == "DEMO-D1" for e in history["evidence"])
            evidence = unpack(
                await session.call_tool("get_decision_evidence", {"decision_id": "DEC-DEMO-D2"})
            )
            assert evidence["evidence"][0]["source_id"] == "DEMO-D2"
            return {
                "tools_discovered": sorted(expected),
                "successful_tool_calls": 3,
                "tool_calls_attempted": 3,
                "current_value": context["current_decisions"][0]["selected_value"],
                "restricted_marker_leaked": False,
                "transport": "stdio -> authenticated REST",
                "context": context,
            }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="demo.agent")
    parser.add_argument("--output")
    args = parser.parse_args()
    result = asyncio.run(probe(args.api, args.username, os.environ.get("DEMO_PASSWORD", "ContextDemo!2026")))
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "context"}, indent=2))


if __name__ == "__main__":
    main()
