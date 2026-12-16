import os
import sys
from functools import lru_cache
from pathlib import Path

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import AzureChatOpenAI

PROJECT_ROOT = Path(__file__).resolve().parents[2]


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
        }
    )


def _tolerate_errors(tools: list[BaseTool]) -> list[BaseTool]:
    """Return tool errors to the agent as observations instead of raising.

    External APIs (e.g. Overpass) fail intermittently; the agent can then retry
    or fall back to another tool rather than crashing the whole request.
    """
    for tool in tools:
        tool.handle_tool_error = True
    return tools


async def get_weather_tools() -> list[BaseTool]:
    return _tolerate_errors(await get_mcp_client().get_tools(server_name="weather"))


async def get_osm_tools() -> list[BaseTool]:
    return _tolerate_errors(await get_mcp_client().get_tools(server_name="osm"))
