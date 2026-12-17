"""FastAPI backend for the React frontend.

Routes are thin: validate input, call the LangGraph orchestrator, return.
The conversation state (profile, hikes, choices) lives in the frontend.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.langGraph import HikeGraph

from .schemas import StepRequest, StepResponse

load_dotenv(override=True)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"

app = FastAPI(title="Weather-Aware Hiking Day Planner")

_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

hike_graph = HikeGraph()


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/step", response_model=StepResponse)
async def step(req: StepRequest) -> StepResponse:
    data = await hike_graph.astep(req.message, req.state.model_dump())
    return StepResponse(**data)


# Serve the built React app (`npm run build`) from the same origin, if present.
if FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        candidate = (FRONTEND_DIST / path).resolve()
        if path and candidate.is_file() and FRONTEND_DIST in candidate.parents:
            return FileResponse(candidate)
        if "." in Path(path).name or path.startswith("api/"):
            # Missing file (e.g. no logo.png yet) or unknown API route: 404, not the SPA.
            raise HTTPException(status_code=404)
        return FileResponse(FRONTEND_DIST / "index.html")
