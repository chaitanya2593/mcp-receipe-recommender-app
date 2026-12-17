"""Restaurant finder skill - glue for ``restaurant-finder/SKILL.md``.

The instructions and tool allowlist live in SKILL.md; this module supplies the
per-turn data (hike, trailhead, bounding box, preferences).
"""

from langchain.agents import AgentExecutor

from ..agents import skill_agent
from .hike_planner import Hike
from .loader import Skill, load_skill

# Half-size of the search box around the trailhead (~3 km either way at Alpine latitudes).
_LAT_PAD = 0.03
_LON_PAD = 0.045


def skill() -> Skill:
    return load_skill("restaurant-finder")


def task(hike: Hike, location: str, food_preferences: str) -> str:
    lines = [
        f"Hike: {hike['name']}",
        f"Area: {location}",
        f"Food preferences: {food_preferences}",
    ]
    if hike["start_lat"] is not None and hike["start_lon"] is not None:
        lat, lon = hike["start_lat"], hike["start_lon"]
        lines += [
            f"Trailhead: latitude {lat}, longitude {lon}",
            f"Bounding box: south={lat - _LAT_PAD:.4f}, west={lon - _LON_PAD:.4f}, "
            f"north={lat + _LAT_PAD:.4f}, east={lon + _LON_PAD:.4f}",
        ]
    else:
        lines.append("Trailhead: unknown (no coordinates)")
    return "\n".join(lines)


async def get_agent() -> AgentExecutor:
    return await skill_agent(skill())
