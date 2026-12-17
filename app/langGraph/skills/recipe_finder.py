"""Recipe finder skill - glue for ``recipe-finder/SKILL.md`` (no MCP tools).

The instructions live in SKILL.md; this module supplies the per-turn data.
"""

from typing import Any, Optional

from langchain_core.runnables import Runnable

from ..agents import skill_chain
from .hike_planner import Hike
from .loader import Skill, load_skill


def skill() -> Skill:
    return load_skill("recipe-finder")


def task(
    dish: Optional[str],
    food_preferences: Optional[str],
    hike: Optional[Hike],
    weather_summary: Optional[str],
) -> str:
    effort = "unknown"
    if hike is not None:
        parts = [hike["name"]]
        if hike["distance_km"] is not None:
            parts.append(f"{hike['distance_km']:g} km")
        if hike["gain_m"] is not None:
            parts.append(f"+{hike['gain_m']} m")
        effort = ", ".join(parts)
    return (
        f"Dish or craving: {dish or 'none - suggest a post-hike recovery meal'}\n"
        f"Food preferences: {food_preferences or 'none stated'}\n"
        f"Today's hike: {effort}\n"
        f"Weather: {weather_summary or 'unknown'}"
    )


def get_chain() -> Runnable[dict[str, Any], str]:
    return skill_chain(skill())
