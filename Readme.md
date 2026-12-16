# Weather-Aware Cuisine Recommender

The app is designed for food lovers who would like to try different receipes either well structured receipe or place to order it.

A React + FastAPI + LangGraph + MCP application that routes a food request into one of two paths:
- `prepare`: generate a weather-aware recipe
- `order`: find nearby places via OSM tools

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

Copy `.env.example` to `.env` and fill in the Azure OpenAI values. Then:

```bash
make api               # FastAPI backend on http://localhost:8000
make frontend-install  # once: npm install in frontend/
make frontend          # React dev server on http://localhost:5173 (proxies /api to :8000)
```


## Architecture
- **React Frontend** (`frontend/`): Vite + TypeScript chat UI with a blue gradient theme (`src/theme.ts`).
- **FastAPI Backend** (`app/api/`): thin `/api/extract` and `/api/run` routes over `RecipeGraph`.
- **RecipeGraph** (`app/langGraph/`): LangGraph `StateGraph` that orchestrates the workflow; LangChain agents/chains run as graph nodes.
- **MCP Servers**: Separate servers for weather data and place-finding.


### MCP Servers (Used in Project)

| MCP Server | Command / Path | Used By | Purpose |
|---|---|---|---|
| Weather MCP | `app/servers/weather_server.py` | Weather Specialist | Coordinates lookup and current weather retrieval |
| Fetch MCP | `python -m mcp_server_fetch` | Configured (not in main route) | Generic fetch capability for extensible workflows |
| OSM MCP | `app/servers/osm_server.py` (wraps `osm-mcp-server`) | Local Place Finder | Nearby places and map-based search |



## References

- https://react.dev/
- https://fastapi.tiangolo.com/
- https://langchain-ai.github.io/langgraph/
- https://open-meteo.com/en/docs
- https://github.com/astral-sh/uv
- https://mcpservers.org/search
