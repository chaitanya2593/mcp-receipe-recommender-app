from typing import Literal, Optional

from pydantic import BaseModel, Field

Stage = Literal["profile", "hikes", "food", "recipe", "done"]


class Hike(BaseModel):
    name: str
    distance_km: Optional[float] = None
    gain_m: Optional[int] = None
    start_lat: Optional[float] = None
    start_lon: Optional[float] = None
    summary: str = ""
    osm_relation_id: Optional[int] = Field(default=None, gt=0)


class PlanState(BaseModel):
    """Conversation state, held by the frontend and echoed back each turn."""

    stage: Stage = "profile"
    location: Optional[str] = None
    difficulty: Optional[Literal["easy", "moderate", "hard"]] = None
    experience: Optional[Literal["beginner", "intermediate", "experienced"]] = None
    age: Optional[int] = Field(default=None, ge=3, le=100)
    search_radius_km: Optional[int] = Field(default=None, ge=1, le=50)
    weather_summary: Optional[str] = None
    hikes: list[Hike] = Field(default_factory=list)
    selected_hike: Optional[Hike] = None
    food_preferences: Optional[str] = None
    eateries: Optional[str] = None
    dish: Optional[str] = None
    recipe: Optional[str] = None


class StepRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    state: PlanState = Field(default_factory=PlanState)


class StepResponse(BaseModel):
    reply: str
    state: PlanState
