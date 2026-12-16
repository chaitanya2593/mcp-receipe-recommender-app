import asyncio
from typing import Any, Dict, Optional

from .graph import build_graph


class RecipeGraph:
    """
    LangGraph-backed orchestrator used by the API:
    - Always fetch weather first
    - If action is missing: request clarification
    - prepare -> chef chain
    - order -> place finder agent

    Async methods (``aextract_item_place`` / ``arun``) are for callers that
    already run an event loop (FastAPI); the sync wrappers are for scripts/tests.
    """

    def __init__(self) -> None:
        self._graph = build_graph()

    async def aextract_item_place(
        self, user_text: str, default_city: str = "Munich"
    ) -> Dict[str, str]:
        final_state = await self._graph.ainvoke(
            {"user_text": user_text, "default_city": default_city}
        )
        return {
            "item_name": final_state.get("item_name") or user_text.strip(),
            "place": final_state.get("place") or default_city,
        }

    async def arun(
        self, item_name: str, place: str = "Munich", action: Optional[str] = None
    ) -> Dict[str, Any]:
        final_state = await self._graph.ainvoke(
            {"item_name": item_name, "place": place, "action": action}
        )

        result: Dict[str, Any] = {
            "item_name": item_name,
            "place": place,
            "action": final_state.get("action"),
            "weather": {"conditions": final_state.get("weather_summary")},
            "clarification_needed": final_state.get("clarification_needed", False),
        }

        if result["clarification_needed"]:
            result["supervisor_prompt"] = final_state.get("supervisor_prompt")
        if final_state.get("recipe") is not None:
            result["recipe"] = final_state["recipe"]
        if final_state.get("places") is not None:
            result["places"] = final_state["places"]

        return result

    def extract_item_place(self, user_text: str, default_city: str = "Munich") -> Dict[str, str]:
        return asyncio.run(self.aextract_item_place(user_text, default_city))

    def run(self, item_name: str, place: str = "Munich", action: Optional[str] = None) -> Dict[str, Any]:
        return asyncio.run(self.arun(item_name, place, action))
