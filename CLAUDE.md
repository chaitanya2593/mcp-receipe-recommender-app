# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A **Hike Planner** that uses LangChain agents + LangGraph orchestration and MCP (Model Context Protocol) servers to plan a hiking day: recommend trails for the hiker's profile and the weather, find places to eat on the route, and optionally suggest a recipe to cook afterwards. The orchestration lives in `app/langGraph/`; every LLM step is a `SKILL.md` skill (Agent Skills format) in `app/langGraph/skills/` — three user-facing (hike-planner, restaurant-finder, recipe-finder) plus two supporting (intake, weather-check).


**Required env vars** (see `.env.example`):
- `AZURE_OPENAI_API_KEY`
- `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_API_VERSION`
- `AZURE_OPENAI_DEPLOYMENT`
- optional `HIKE_OVERPASS_UA` (contact for Overpass, used by hike-finder; generic default otherwise)

Tests live in `tests/` (`make test` / `uv run pytest`); LLM and MCP calls are mocked.

Run locally: `make api` (port 8000) + `make frontend` (port 5173; proxies `/api`). The conversation state (`PlanState`) is kept in the React app and sent with every `POST /api/step`; the backend is stateless.

This is a personal repo: no employer names, logos, brand colours, or infra. The theme is a blue gradient, and the user-supplied icons are `frontend/public/icon2.png` (header) and `icon1.png` (assistant avatar).

## Architecture

```
React UI (frontend/, Vite + TS) — holds PlanState, renders quick-reply chips per stage
    └── FastAPI (app/api/main.py) — POST /api/step {message, state} -> {reply, state}
        └── HikeGraph (app/langGraph/hike_graph.py) — wraps a LangGraph StateGraph
            ├── intake node → intake skill (or button fast-path) → extracts profile/choices as JSON
            └── conditional edges route by stage:
                 ├── "profile": missing fields → ask_profile
                 │              complete → weather-check skill (Weather MCP) → plan_hikes (hike-planner skill, hike-finder MCP)
                 ├── "hikes":   pick a hike → ask_food (or find_food if prefs known)
                 ├── "food":    prefs → find_food (restaurant-finder skill, OSM MCP + hike-finder list_pois) | skip → offer_recipe
                 ├── "recipe":  yes/dish → cook (recipe-finder skill, no MCP) | no → wrap_up
                 └── "done":    next message restarts with the same profile
```

### Conversation flow

1. Hiker gives area, difficulty, experience, age → weather + 3 trail picks
2. Hiker picks a trail → asked for food preferences → eateries/huts on the route
3. Asked whether to cook at home → recipe (or wrap up)

Profile → `find_hikes` distance/elevation filters is deterministic (`app/langGraph/profile.py`), not LLM-decided.

**Search speed (demo):** `find_hikes` is CPU-bound inside hike-finder (brute-force route × parking/transit distance checks, plus loop composition and rate-limited elevation lookups). So: hike-finder is launched through `app/servers/hike_finder_server.py`, which swaps in grid-indexed `car_accessible` / `transit_access` with identical results (verified: 6000 randomized comparisons + byte-identical real output; Augsburg 34.7 s → 1.0 s) — re-verify if you bump the pinned commit, since it patches private functions; search radius is always 15 km unless the hiker asks for more (`profile.search_radius_km`, capped at 50); `HIKE_AREA_LOOPS=0` (named OSM routes only, set in `config._hike_finder_env`); `near_misses=false` (skips the nearest-parking/transit scans); the hike-planner skill makes ONE search and never auto-widens; `min_gain_m` is NOT sent (flat regions like Munich/Augsburg have no 300 m+ trails) — the target climb is a ranking preference in the task. Don't reintroduce `circular_routes`/loop composition or automatic retries without measuring — each search costs 15–100 s.

### Skills (SKILL.md + MCP)

Each skill is `app/langGraph/skills/<name>/SKILL.md`, kept valid against the Agent Skills spec (name matches the directory; custom fields under `metadata` as space-separated strings). Skills with `mcp-servers` become tool-calling agents over exactly the `allowed-tools` (a missing tool fails loudly); skills without become plain chains. Instructions and output formats belong in SKILL.md; the paired `<name_with_underscores>.py` only passes per-turn data and parses output. LangGraph — not the LLM — decides which skill runs. System prompts are passed as literal `SystemMessage`s, so braces in SKILL.md are safe. There are no prompts in Python — `prompts.py` is gone. To add a skill: add the folder + glue module, register the server in `config.MCP_SERVERS` if new, and add a graph node.

### Key files

| File | Purpose |
|------|---------|
| `app/langGraph/hike_graph.py` | `HikeGraph.astep(message, state)` — one conversation turn |
| `app/langGraph/graph.py` | LangGraph `StateGraph` — `PlanState`, nodes, stage routing, `build_graph()` |
| `app/langGraph/profile.py` | Difficulty/experience/age → hike search filters |
| `app/langGraph/skills/<name>/SKILL.md` | Skill definitions — frontmatter `name`/`description` + `metadata.mcp-servers` / `metadata.allowed-tools`; body = agent instructions |
| `app/langGraph/skills/loader.py` | Parses/validates SKILL.md (`load_skill`, `discover_skills`) |
| `app/langGraph/skills/hike_planner.py` | Skill 1 glue — per-turn data for `hike-planner`, JSON parsing |
| `app/langGraph/skills/restaurant_finder.py` | Skill 2 glue — per-turn data for `restaurant-finder` (trailhead, bbox, prefs) |
| `app/langGraph/skills/recipe_finder.py` | Skill 3 glue — per-turn data for `recipe-finder` (no MCP) |
| `app/langGraph/skills/intake.py` / `weather.py` | Glue for the supporting `intake` and `weather-check` skills |
| `app/langGraph/agents.py` | Shared builders; `skill_agent` / `skill_chain` turn a SKILL.md into an agent or chain |
| `app/langGraph/config.py` | Azure OpenAI LLM + MCP client (`langchain-mcp-adapters`) |
| `app/servers/weather_server.py` | Custom MCP server wrapping Open-Meteo geocoding + forecast APIs |

### MCP Servers

| Server | Launch command | Purpose |
|--------|---------------|---------|
| Weather | `python app/servers/weather_server.py` | Custom — geocoding + weather via Open-Meteo |
| Hike Finder | `uvx --from "hike-finder-mcp[mcp] @ git+…@<commit>" python -I app/servers/hike_finder_server.py` (wrapper with faster access checks) | External ([boykoneov/hike-finder-mcp](https://github.com/boykoneov/hike-finder-mcp)) — OSM trails with distance/elevation, POIs (huts, refreshments). Runs in its own uvx env because it needs `mcp>=2`; pinned to a commit in `config.py` |
| OSM | `python app/servers/osm_server.py` | Wrapper around the `osm-mcp-server` package (sets a User-Agent Overpass accepts) — map-based place search |
| Fetch | `python -m mcp_server_fetch` | External package — generic HTTP fetching |

MCP servers are configured in `app/langGraph/config.py` (via `MultiServerMCPClient` from `langchain-mcp-adapters`) and their tools are bound to the LangChain agents that need them. Note: `langchain-mcp-adapters` is pinned to `<0.2` because 0.2.x requires `langchain-core>=1.0`, while the project is pinned to the langchain 0.3 line (`langchain<1.0`, which still ships `AgentExecutor`).