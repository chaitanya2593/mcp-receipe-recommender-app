"""Tests for MCP tool error handling in app/langGraph/config.py."""
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.tools import StructuredTool
from mcp.shared.exceptions import McpError
from mcp.types import ErrorData

from app.langGraph import config


def _mcp_error(message: str) -> McpError:
    return McpError(ErrorData(code=-32603, message=message))


def _tool(coroutine: AsyncMock) -> StructuredTool:
    tool = StructuredTool(
        name="find_hikes",
        description="",
        args_schema={"type": "object", "properties": {"place": {"type": "string"}}},
        coroutine=coroutine,
        response_format="content_and_artifact",
    )
    return config._tolerate_errors([tool])[0]


@pytest.fixture(autouse=True)
def no_sleep():
    with patch.object(config, "RETRY_DELAY_S", 0):
        yield


@pytest.mark.asyncio
async def test_transient_error_is_retried_then_succeeds():
    coro = AsyncMock(side_effect=[_mcp_error("502 Server Error: Bad Gateway"), ("trails", None)])
    assert await _tool(coro).ainvoke({"place": "Garmisch"}) == "trails"
    assert coro.await_count == 2


@pytest.mark.asyncio
async def test_persistent_error_becomes_observation_not_crash():
    coro = AsyncMock(side_effect=_mcp_error("502 Server Error: Bad Gateway"))
    out = await _tool(coro).ainvoke({"place": "Garmisch"})
    assert "temporarily unavailable" in out and "502" in out
    assert coro.await_count == 2


@pytest.mark.asyncio
async def test_non_transient_error_is_not_retried():
    coro = AsyncMock(side_effect=_mcp_error("unknown place"))
    out = await _tool(coro).ainvoke({"place": "Atlantis"})
    assert "unknown place" in out
    assert coro.await_count == 1


def test_hike_finder_runs_through_fast_wrapper_isolated():
    conn = config.get_mcp_client().connections["hikes"]
    args = conn["args"]
    assert args[-1].endswith("app/servers/hike_finder_server.py")
    assert args[args.index("python") + 1] == "-I"
