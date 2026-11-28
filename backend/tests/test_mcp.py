import asyncio
import os
import pytest
from scripts.test_mcp_client import probe


@pytest.mark.integration
def test_real_mcp_client():
    url = os.environ.get("CONTEXT_LIVE_URL")
    if not url:
        pytest.skip("Set CONTEXT_LIVE_URL to a running seeded API for the actual MCP transport test")
    result = asyncio.run(probe(url))
    assert result["successful_tool_calls"] == 3
    assert not result["restricted_marker_leaked"]
