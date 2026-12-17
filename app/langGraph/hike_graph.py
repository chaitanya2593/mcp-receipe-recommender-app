import asyncio
from typing import Any

from .graph import PlanState, build_graph

# Fields the frontend keeps between turns (per-turn signals are dropped).
PERSISTED_FIELDS = (
    "stage",
    "location",
    "difficulty",
    "experience",
    "age",
    "search_radius_km",
    "weather_summary",
    "hikes",
    "selected_hike",
    "food_preferences",
    "eateries",
    "dish",
    "recipe",
)


class HikeGraph:
    """LangGraph-backed hiking day planner used by the API.

    Stateless: each call takes the plan state the client holds plus the new
    message, runs one graph turn, and returns the reply and updated state.
    """

    def __init__(self) -> None:
        self._graph = build_graph()

    async def astep(self, message: str, state: dict[str, Any]) -> dict[str, Any]:
        graph_input: PlanState = {**state, "message": message}  # type: ignore[typeddict-item]
        if graph_input.get("stage") == "done":
            # A message after the plan is finished starts a new plan with the same profile.
            keep = ("location", "difficulty", "experience", "age", "search_radius_km")
            graph_input = {
                "message": message,
                "stage": "profile",
                **{k: state.get(k) for k in keep},  # type: ignore[typeddict-item]
            }
        final = await self._graph.ainvoke(graph_input)
        return {
            "reply": final.get("reply", ""),
            "state": {k: final[k] for k in PERSISTED_FIELDS if k in final},
        }

    def step(self, message: str, state: dict[str, Any]) -> dict[str, Any]:
        return asyncio.run(self.astep(message, state))
