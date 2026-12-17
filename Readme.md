# Hike Planner

Plan a hiking day in one chat. A React + FastAPI + LangGraph + MCP app with three skills:

1. **Hike planner** - asks for area, difficulty, experience and age, checks the weather, and recommends real trails via the [hike-finder MCP](https://github.com/boykoneov/hike-finder-mcp) (OpenStreetMap trails with distance and elevation gain).
2. **Restaurant finder** - asks for food preferences and lists huts, cafés and restaurants at the trailhead and along the route (OSM MCP + hike-finder POIs).
3. **Recipe finder** - optionally suggests a post-hike recipe to cook at home.

## Demo

![Hike Planner: weather summary and three trail picks near Augsburg with map links](resources/example.png)

## Local Setup (with uv)

1. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```
2. Install [uv](https://github.com/astral-sh/uv) if needed:
   ```bash
   pip install uv
   ```
3. Sync dependencies:
   ```bash
   uv sync
   ```

## Run

Copy `.env.example` to `.env` and fill in the Azure OpenAI values. Optionally set
`HIKE_OVERPASS_UA` to a contact email/URL (Overpass asks for one; a generic default is used otherwise).
The hike-finder MCP server is launched with `uvx` in its own environment (it needs `mcp>=2`, this
project is pinned to `mcp<2`), so `uv` must be on your `PATH`; the first request builds it from GitHub. Then:

```bash
make api               # FastAPI backend on http://localhost:8000
make frontend-install  # once: npm install in frontend/
make frontend          # React dev server on http://localhost:5173 (proxies /api to :8000)
```


## Architecture
- **React Frontend** (`frontend/`): Vite + TypeScript chat UI with a blue gradient theme (`src/theme.ts`).
- **FastAPI Backend** (`app/api/`): one thin `POST /api/step` route over `HikeGraph`; the conversation state lives in the frontend and is sent with every message.
- **HikeGraph** (`app/langGraph/`): LangGraph `StateGraph` that moves through the stages profile -> hikes -> food -> recipe -> done.
- **Skills** (`app/langGraph/skills/<name>/SKILL.md`): every LLM step - the three skills above plus `intake` (reads each message) and `weather-check` (Weather MCP) - with its instructions and the MCP servers/tools it may use, in the Agent Skills format. Edit the markdown to change behaviour.
- **MCP Servers**: weather, hike-finder, and OSM.


### MCP Servers (Used in Project)

| MCP Server | Command / Path | Used By | Purpose |
|---|---|---|---|
| Weather MCP | `app/servers/weather_server.py` | weather-check skill | Coordinates lookup and current weather retrieval |
| Fetch MCP | `python -m mcp_server_fetch` | Configured (not in main route) | Generic fetch capability for extensible workflows |
| Hike Finder MCP | `app/servers/hike_finder_server.py` (wraps `hike-finder-mcp` with faster access checks, run via `uvx`) | Hike planner, restaurant finder (`list_pois`) | Trail search with distance/elevation, huts and refreshments |
| OSM MCP | `app/servers/osm_server.py` (wraps `osm-mcp-server`) | Restaurant finder | Nearby places and map-based search |



## References

- https://react.dev/
- https://fastapi.tiangolo.com/
- https://langchain-ai.github.io/langgraph/
- https://open-meteo.com/en/docs
- https://github.com/astral-sh/uv
- https://mcpservers.org/search


Note: This repo is for personal exploration.