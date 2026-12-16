from typing import Literal, Optional

from pydantic import BaseModel, Field


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1)
    default_city: str = "Munich"


class ExtractResponse(BaseModel):
    item_name: str
    place: str


class RunRequest(BaseModel):
    item_name: str = Field(min_length=1)
    place: str = "Munich"
    action: Optional[Literal["order", "prepare"]] = None


class Weather(BaseModel):
    conditions: Optional[str] = None


class RunResponse(BaseModel):
    item_name: str
    place: str
    action: Optional[str] = None
    weather: Weather
    clarification_needed: bool
    supervisor_prompt: Optional[str] = None
    recipe: Optional[str] = None
    places: Optional[str] = None
