"""Launch the third-party `osm-mcp-server` with a real User-Agent.

osm-mcp-server calls the Overpass API through aiohttp without setting a
User-Agent, and overpass-api.de now answers aiohttp's default UA with
HTTP 406. We patch aiohttp so every session it creates sends our UA
(unless the caller already set one), then hand off to the package's main().
"""

from typing import Any

import aiohttp

USER_AGENT = "weather-cuisine-recommender/1.0 (personal demo)"

_original_init = aiohttp.ClientSession.__init__


def _init_with_user_agent(self: aiohttp.ClientSession, *args: Any, **kwargs: Any) -> None:
    headers = dict(kwargs.get("headers") or {})
    if not any(k.lower() == "user-agent" for k in headers):
        headers["User-Agent"] = USER_AGENT
    kwargs["headers"] = headers
    _original_init(self, *args, **kwargs)


aiohttp.ClientSession.__init__ = _init_with_user_agent  # type: ignore[method-assign]

from osm_mcp_server import main  # noqa: E402  (must import after the patch)

if __name__ == "__main__":
    main()
