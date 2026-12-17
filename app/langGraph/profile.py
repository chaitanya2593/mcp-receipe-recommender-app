"""Hiker profile -> hike-finder search filters.

Deterministic domain logic (no LLM): difficulty sets a base distance/elevation
band, which is then scaled down for beginners, kids, and older hikers.
"""

from dataclasses import dataclass
from typing import Literal, Optional, get_args

Difficulty = Literal["easy", "moderate", "hard"]
Experience = Literal["beginner", "intermediate", "experienced"]

DIFFICULTIES: tuple[str, ...] = get_args(Difficulty)
EXPERIENCES: tuple[str, ...] = get_args(Experience)

MIN_AGE = 3
MAX_AGE = 100

# Trail search radius: always the default unless the hiker asks for MORE.
# Search time grows fast with area (hike-finder checks every route against every
# parking lot / transit stop), so wider searches are capped.
DEFAULT_RADIUS_KM = 15
MAX_RADIUS_KM = 50

# difficulty -> (min_distance_km, max_distance_km, min_gain_m, max_gain_m)
_BASE: dict[str, tuple[float, float, int, int]] = {
    "easy": (3.0, 10.0, 0, 400),
    "moderate": (6.0, 16.0, 300, 900),
    "hard": (10.0, 25.0, 800, 1800),
}


@dataclass(frozen=True)
class HikeFilters:
    min_distance_km: float
    max_distance_km: float
    min_gain_m: int
    max_gain_m: int
    effective_difficulty: str
    note: Optional[str] = None


def _age_scale(age: int) -> float:
    if age < 12:
        return 0.6
    if age < 16:
        return 0.8
    if age >= 70:
        return 0.6
    if age >= 60:
        return 0.75
    return 1.0


def search_radius_km(requested: Optional[int]) -> int:
    """15 km unless the hiker asked for more (capped at MAX_RADIUS_KM)."""
    if requested is None or requested <= DEFAULT_RADIUS_KM:
        return DEFAULT_RADIUS_KM
    return min(requested, MAX_RADIUS_KM)


def hike_filters(difficulty: str, experience: str, age: int) -> HikeFilters:
    """Translate a hiker profile into find_hikes distance/gain filters."""
    if difficulty not in _BASE:
        raise ValueError(f"Unknown difficulty: {difficulty!r}")
    if experience not in EXPERIENCES:
        raise ValueError(f"Unknown experience: {experience!r}")

    note: Optional[str] = None
    effective = difficulty
    if experience == "beginner" and difficulty == "hard":
        effective = "moderate"
        note = "As a beginner I've capped this at moderate trails - build up to the hard ones."

    min_d, max_d, min_g, max_g = _BASE[effective]
    scale = _age_scale(age) * (0.85 if experience == "beginner" else 1.0)

    return HikeFilters(
        min_distance_km=round(min_d * scale, 1),
        max_distance_km=round(max_d * scale, 1),
        min_gain_m=int(min_g * scale),
        max_gain_m=int(max_g * scale),
        effective_difficulty=effective,
        note=note,
    )
