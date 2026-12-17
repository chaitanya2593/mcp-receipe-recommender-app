"""Hike planner skill - glue for ``hike-planner/SKILL.md``.

The instructions live in SKILL.md; this module supplies the per-turn data
(profile, filters, weather) and parses the agent's JSON answer.
"""

import json
from typing import Any, NotRequired, Optional, TypedDict

from langchain.agents import AgentExecutor

from ..agents import skill_agent
from ..profile import HikeFilters
from .loader import Skill, load_skill


def skill() -> Skill:
    return load_skill("hike-planner")


class Hike(TypedDict):
    name: str
    distance_km: Optional[float]
    gain_m: Optional[int]
    start_lat: Optional[float]
    start_lon: Optional[float]
    summary: str
    osm_relation_id: NotRequired[Optional[int]]


def task(
    location: str,
    difficulty: str,
    experience: str,
    age: int,
    filters: HikeFilters,
    radius_km: int,
    weather_summary: Optional[str],
) -> str:
    # No min_gain_m in the search: in flat regions it would return nothing. The
    # target climb is a ranking preference instead (see SKILL.md).
    search = (
        f"place_radius_km={radius_km}, near_misses=false, "
        f"min_distance_km={filters.min_distance_km}, max_distance_km={filters.max_distance_km}, "
        f"max_gain_m={filters.max_gain_m}"
        + (", ferrata=false" if experience != "experienced" else "")
    )
    return (
        f"Location: {location}\n"
        f"Difficulty: {difficulty} (searching as {filters.effective_difficulty})\n"
        f"Experience: {experience}\n"
        f"Age: {age}\n"
        f"Weather: {weather_summary or 'unknown'}\n"
        f"Search filters: {search}\n"
        f"Preferred climb: {filters.min_gain_m}-{filters.max_gain_m} m"
    )


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[: -len("```")]
    return text.strip()


def _opt_float(value: Any) -> Optional[float]:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _load(raw: str) -> Any:
    try:
        return json.loads(_strip_code_fences(raw))
    except (json.JSONDecodeError, TypeError):
        return None


def parse_error(raw: str) -> Optional[str]:
    """Return the agent-reported tool failure, if any."""
    data = _load(raw)
    error = data.get("error") if isinstance(data, dict) else None
    text = str(error).strip() if error else ""
    return text or None


def _opt_relation_id(value: Any) -> Optional[int]:
    try:
        rid = int(value)
    except (TypeError, ValueError):
        return None
    return rid if rid > 0 else None


def parse_hikes(raw: str) -> list[Hike]:
    """Parse the agent's JSON answer; malformed entries are dropped."""
    data = _load(raw)
    items = data.get("hikes") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []

    hikes: list[Hike] = []
    for item in items[:3]:
        if not isinstance(item, dict) or not str(item.get("name") or "").strip():
            continue
        gain = _opt_float(item.get("gain_m"))
        hikes.append(
            Hike(
                name=str(item["name"]).strip(),
                distance_km=_opt_float(item.get("distance_km")),
                gain_m=int(gain) if gain is not None else None,
                start_lat=_opt_float(item.get("start_lat")),
                start_lon=_opt_float(item.get("start_lon")),
                summary=str(item.get("summary") or "").strip(),
                osm_relation_id=_opt_relation_id(item.get("osm_relation_id")),
            )
        )
    return hikes


def map_links(hike: Hike) -> list[str]:
    """Markdown links built from tool data (never from LLM-written URLs)."""
    links: list[str] = []
    lat, lon = hike["start_lat"], hike["start_lon"]
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        links.append(
            f"[📍 Trailhead on Google Maps](https://www.google.com/maps/search/?api=1&query={lat},{lon})"
        )
    rid = hike.get("osm_relation_id")
    if rid:
        links.append(f"[🗺️ Route on OpenStreetMap](https://www.openstreetmap.org/relation/{rid})")
        links.append(f"[Waymarked Trails](https://hiking.waymarkedtrails.org/#route?id={rid})")
    return links


def format_hike(index: int, hike: Hike) -> str:
    stats = []
    if hike["distance_km"] is not None:
        stats.append(f"{hike['distance_km']:g} km")
    if hike["gain_m"] is not None:
        stats.append(f"+{hike['gain_m']} m")
    lines = [f"**{index}. {hike['name']}**" + (f" - {', '.join(stats)}" if stats else "")]
    if hike["summary"]:
        lines.append(hike["summary"])
    links = map_links(hike)
    if links:
        lines.append(" · ".join(links))
    return "  \n".join(lines)


async def get_agent() -> AgentExecutor:
    return await skill_agent(skill())
