import asyncio
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from functools import lru_cache, wraps
from pathlib import Path
from typing import Any, Optional

from langchain_core.tools import BaseTool, StructuredTool, ToolException
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import AzureChatOpenAI
from mcp.client.stdio import get_default_environment

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Upstream errors (Overpass/Nominatim) worth one retry before giving up.
_TRANSIENT_MARKERS = ("429", "502", "503", "504", "timeout", "timed out")
RETRY_DELAY_S = 2.0

# hike-finder-mcp needs mcp>=2 while this project is pinned to mcp<2, so it runs
# in its own uvx-managed env (stdio transport is version-agnostic). Pinned to
# the commit we tested against.
HIKE_FINDER_SOURCE = (
    "hike-finder-mcp[mcp] @ git+https://github.com/boykoneov/hike-finder-mcp"
    "@fcb3e550b2863dd3a89cdddd643f74ac683d78ae"
)
# Overpass answers 406 without an identifying User-Agent / contact.
DEFAULT_OVERPASS_UA = "weather-hike-planner/1.0 (personal demo)"


@lru_cache(maxsize=1)
def get_llm() -> AzureChatOpenAI:
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT")
    if not deployment:
        raise ValueError("Missing environment variable: AZURE_OPENAI_DEPLOYMENT")
    return AzureChatOpenAI(
        azure_deployment=deployment,
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
        temperature=1,
    )


def _hike_finder_env() -> dict[str, str]:
    env = get_default_environment()
    env["HIKE_OVERPASS_UA"] = os.getenv("HIKE_OVERPASS_UA") or DEFAULT_OVERPASS_UA
    # Speed: named OSM routes only. Composing loops from the walking network is the
    # slowest part of a search (~1000 candidate loops per city-sized area).
    env["HIKE_AREA_LOOPS"] = "0"
    return env


MCP_SERVERS = ("weather", "osm", "hikes")


@lru_cache(maxsize=1)
def get_mcp_client() -> MultiServerMCPClient:
    return MultiServerMCPClient(
        {
            "weather": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [str(PROJECT_ROOT / "app" / "servers" / "weather_server.py")],
            },
            "osm": {
                "transport": "stdio",
                # Wrapper around the osm-mcp-server package that sets a User-Agent
                # (Overpass rejects aiohttp's default UA with HTTP 406).
                "command": sys.executable,
                "args": [str(PROJECT_ROOT / "app" / "servers" / "osm_server.py")],
            },
            "hikes": {
                "transport": "stdio",
                # Wrapper that swaps in faster (result-identical) access checks, run in
                # hike-finder's own uvx env; -I so app/servers can't shadow its imports.
                "command": "uvx",
                "args": [
                    "--from",
                    HIKE_FINDER_SOURCE,
                    "python",
                    "-I",
                    str(PROJECT_ROOT / "app" / "servers" / "hike_finder_server.py"),
                ],
                "env": _hike_finder_env(),
            },
        }
    )


def _is_transient(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _TRANSIENT_MARKERS)


def _guard(
    tool_name: str, coroutine: Callable[..., Awaitable[Any]]
) -> Callable[..., Awaitable[Any]]:
    """Retry transient upstream failures once, then surface errors as ToolException.

    MCP servers report upstream failures (e.g. Overpass 502) as JSON-RPC errors,
    which the adapter raises as McpError - not ToolException - so
    ``handle_tool_error`` alone would let them crash the graph.
    """

    @wraps(coroutine)
    async def guarded(*args: Any, **kwargs: Any) -> Any:
        try:
            return await coroutine(*args, **kwargs)
        except ToolException:
            raise
        except Exception as exc:  # noqa: BLE001 - any tool failure becomes an observation
            if not _is_transient(exc):
                logger.warning("MCP tool %s failed: %s", tool_name, exc)
                raise ToolException(f"{tool_name} failed: {exc}") from exc
            logger.warning("MCP tool %s transient failure, retrying: %s", tool_name, exc)
        await asyncio.sleep(RETRY_DELAY_S)
        try:
            return await coroutine(*args, **kwargs)
        except ToolException:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("MCP tool %s failed after retry: %s", tool_name, exc)
            raise ToolException(
                f"{tool_name} failed (upstream service temporarily unavailable): {exc}"
            ) from exc

    return guarded


def _tolerate_errors(tools: list[BaseTool]) -> list[BaseTool]:
    """Return tool errors to the agent as observations instead of raising.

    External APIs (e.g. Overpass) fail intermittently; the agent can then retry
    or fall back to another tool rather than crashing the whole request.
    """
    for tool in tools:
        if isinstance(tool, StructuredTool) and tool.coroutine is not None:
            tool.coroutine = _guard(tool.name, tool.coroutine)
        tool.handle_tool_error = True
    return tools


async def get_server_tools(server: str) -> list[BaseTool]:
    if server not in MCP_SERVERS:
        raise ValueError(f"Unknown MCP server {server!r}; known: {', '.join(MCP_SERVERS)}")
    return _tolerate_errors(await get_mcp_client().get_tools(server_name=server))


async def get_tools_for(
    servers: tuple[str, ...], allowed: Optional[tuple[str, ...]] = None
) -> list[BaseTool]:
    """Tools from the given MCP servers, optionally restricted to an allowlist.

    Raises if an allowlisted tool is missing, so an upstream rename fails loudly
    instead of silently leaving a skill without its tool.
    """
    tools = [tool for server in servers for tool in await get_server_tools(server)]
    if allowed is None:
        return tools
    by_name = {tool.name: tool for tool in tools}
    missing = [name for name in allowed if name not in by_name]
    if missing:
        raise ValueError(
            f"Tools {missing} not provided by MCP servers {list(servers)}; "
            f"available: {sorted(by_name)}"
        )
    return [by_name[name] for name in allowed]
