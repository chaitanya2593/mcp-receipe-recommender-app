"""LangGraph orchestration for the weather-aware hiking day planner.

Each user message is one graph run. The frontend sends the current plan state
plus the message; the graph interprets the message, then routes by stage:

    START -> intake (skill: intake) -> route
      stage "profile": missing location/difficulty/experience/age -> ask_profile
                       otherwise -> weather (skill: weather-check) -> plan_hikes (skill: hike-planner)
      stage "hikes":   no hike picked -> ask_hike
                       picked, no food prefs -> ask_food
                       picked + food prefs -> find_food (skill: restaurant-finder)
      stage "food":    skip -> offer_recipe | prefs -> find_food
      stage "recipe":  yes -> cook (skill: recipe-finder) | no -> wrap_up | unclear -> offer_recipe
      stage "done":    wrap_up

Every LLM step is a SKILL.md skill (app/langGraph/skills/). Routing between
them is deterministic, so it lives in conditional edges, not an LLM.
"""

import json
from typing import Any, Literal, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .profile import (
    DIFFICULTIES,
    EXPERIENCES,
    MAX_AGE,
    MIN_AGE,
    hike_filters,
    search_radius_km,
)
from .skills import hike_planner, intake, recipe_finder, restaurant_finder, weather
from .skills.hike_planner import Hike

Stage = Literal["profile", "hikes", "food", "recipe", "done"]

PROFILE_FIELDS: dict[str, str] = {
    "location": "**where** you'd like to hike (town or region)",
    "difficulty": "the **difficulty** you're after (easy / moderate / hard)",
    "experience": "your **experience** level (beginner / intermediate / experienced)",
    "age": "your **age**",
}

_NO = {"no", "nope", "no thanks", "no, thanks", "nah", "skip", "none", "not today"}
_YES = {"yes", "yep", "sure", "ok", "okay", "yes please", "surprise me"}


class PlanState(TypedDict, total=False):
    # input for this turn
    message: str
    stage: Stage
    # hiker profile
    location: Optional[str]
    difficulty: Optional[str]
    experience: Optional[str]
    age: Optional[int]
    search_radius_km: Optional[int]  # only set when the hiker asked for a wider search
    # skill results
    weather_summary: Optional[str]
    hikes: list[Hike]
    selected_hike: Optional[Hike]
    food_preferences: Optional[str]
    eateries: Optional[str]
    dish: Optional[str]
    recipe: Optional[str]
    # per-turn intake signals (not persisted by the API)
    skip_food: bool
    wants_recipe: Optional[bool]
    radius_changed: bool
    # output for this turn
    reply: str


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[: -len("```")]
    return text.strip()


def _norm(message: str) -> str:
    return message.strip().lower().rstrip(".!")


def _quick_intake(state: PlanState) -> Optional[dict[str, Any]]:
    """Resolve button clicks / one-word answers without an LLM call."""
    msg = _norm(state.get("message", ""))
    stage = state.get("stage", "profile")
    if stage == "profile":
        if msg in DIFFICULTIES:
            return {"difficulty": msg}
        if msg in EXPERIENCES:
            return {"experience": msg}
    if stage == "hikes" and msg.isdigit():
        return {"hike_number": int(msg)}
    if stage == "food" and msg in _NO:
        return {"skip_food": True}
    if stage == "recipe":
        if msg in _NO:
            return {"wants_recipe": False}
        if msg in _YES:
            return {"wants_recipe": True}
    return None


def _apply_intake(state: PlanState, data: dict[str, Any]) -> PlanState:
    """Validate extracted fields and merge them over the known state."""
    updates: PlanState = {
        "skip_food": bool(data.get("skip_food")),
        "wants_recipe": None,
        "radius_changed": False,
    }

    location = str(data.get("location") or "").strip()
    if location:
        updates["location"] = location
    difficulty = str(data.get("difficulty") or "").strip().lower()
    if difficulty in DIFFICULTIES:
        updates["difficulty"] = difficulty
    experience = str(data.get("experience") or "").strip().lower()
    if experience in EXPERIENCES:
        updates["experience"] = experience
    try:
        age = int(data["age"]) if data.get("age") is not None else None
    except (TypeError, ValueError):
        age = None
    if age is not None and MIN_AGE <= age <= MAX_AGE:
        updates["age"] = age

    try:
        radius = int(data["radius_km"]) if data.get("radius_km") is not None else None
    except (TypeError, ValueError):
        radius = None
    if radius is not None and radius > 0:
        effective = search_radius_km(radius)
        if effective != search_radius_km(state.get("search_radius_km")):
            updates["search_radius_km"] = effective
            updates["radius_changed"] = True

    hikes = state.get("hikes") or []
    number = data.get("hike_number")
    if isinstance(number, int) and 1 <= number <= len(hikes):
        updates["selected_hike"] = hikes[number - 1]

    prefs = str(data.get("food_preferences") or "").strip()
    if prefs:
        updates["food_preferences"] = prefs
    if isinstance(data.get("wants_recipe"), bool):
        updates["wants_recipe"] = data["wants_recipe"]
    dish = str(data.get("dish") or "").strip()
    if dish:
        updates["dish"] = dish
        if updates["wants_recipe"] is None:
            updates["wants_recipe"] = True
    return updates


async def intake_node(state: PlanState) -> PlanState:
    quick = _quick_intake(state)
    if quick is not None:
        return _apply_intake(state, quick)

    known = {k: state.get(k) for k in (*PROFILE_FIELDS, "food_preferences")}
    raw = await intake.get_chain().ainvoke(
        {
            "input": intake.task(
                state.get("message", ""),
                state.get("stage", "profile"),
                known,
                [h["name"] for h in state.get("hikes") or []],
            )
        }
    )
    try:
        data = json.loads(_strip_code_fences(str(raw)))
    except json.JSONDecodeError:
        data = {}
    return _apply_intake(state, data if isinstance(data, dict) else {})


def _missing_profile(state: PlanState) -> list[str]:
    return [field for field in PROFILE_FIELDS if not state.get(field)]


def ask_profile_node(state: PlanState) -> PlanState:
    missing = [PROFILE_FIELDS[f] for f in _missing_profile(state)]
    asks = missing[0] if len(missing) == 1 else ", ".join(missing[:-1]) + " and " + missing[-1]
    return {
        "stage": "profile",
        "reply": f"To find the right trails, tell me {asks}. Any food preferences are welcome too.",
    }


async def weather_node(state: PlanState) -> PlanState:
    agent = await weather.get_agent()
    result = await agent.ainvoke({"input": weather.task(str(state["location"]))})
    return {"weather_summary": result.get("output")}


async def plan_hikes_node(state: PlanState) -> PlanState:
    location = str(state["location"])
    difficulty = str(state["difficulty"])
    experience = str(state["experience"])
    age = int(state["age"] or 0)
    filters = hike_filters(difficulty, experience, age)
    radius = search_radius_km(state.get("search_radius_km"))

    agent = await hike_planner.get_agent()
    result = await agent.ainvoke(
        {
            "input": hike_planner.task(
                location, difficulty, experience, age, filters, radius, state.get("weather_summary")
            )
        }
    )
    raw = str(result.get("output") or "")
    hikes = hike_planner.parse_hikes(raw)
    weather = f"**Weather in {location}:**\n\n{state.get('weather_summary') or '- unknown'}\n\n"

    if not hikes and hike_planner.parse_error(raw):
        return {
            "stage": "profile",
            "hikes": [],
            "reply": weather
            + "The trail data service (OpenStreetMap / Overpass) is temporarily unavailable. "
            "Please send your message again in a minute.",
        }
    if not hikes:
        return {
            "stage": "profile",
            "hikes": [],
            "reply": weather
            + f"I couldn't find marked {filters.effective_difficulty} trails within {radius} km "
            f"of {location}. Try a nearby town or mountain area, a different difficulty, "
            "or ask me to search further (e.g. **search 30 km**).",
        }

    listing = "\n\n".join(hike_planner.format_hike(i, h) for i, h in enumerate(hikes, 1))
    note = f"_{filters.note}_\n\n" if filters.note else ""
    return {
        "stage": "hikes",
        "hikes": hikes,
        "selected_hike": None,
        "reply": weather
        + note
        + f"Here are my picks within {radius} km:\n\n{listing}\n\nWhich one would you like to do?",
    }


def ask_hike_node(state: PlanState) -> PlanState:
    count = len(state.get("hikes") or [])
    return {"stage": "hikes", "reply": f"Please pick a hike by number (1-{count})."}


def ask_food_node(state: PlanState) -> PlanState:
    hike = state.get("selected_hike")
    name = hike["name"] if hike else "your hike"
    return {
        "stage": "food",
        "reply": f"Great choice - **{name}**! Want a food stop on the way? Tell me any "
        "preferences (e.g. vegetarian, mountain hut, beer garden, coffee and cake) "
        "or say **skip**.",
    }


_RECIPE_OFFER = (
    "Fancy cooking something when you get home? Name a dish or craving, "
    "say **surprise me**, or **no thanks**."
)


async def find_food_node(state: PlanState) -> PlanState:
    hike = state.get("selected_hike")
    assert hike is not None
    agent = await restaurant_finder.get_agent()
    result = await agent.ainvoke(
        {
            "input": restaurant_finder.task(
                hike, str(state.get("location")), str(state.get("food_preferences"))
            )
        }
    )
    eateries = str(result.get("output") or "").strip() or "I couldn't find places to eat on this route."
    return {
        "stage": "recipe",
        "eateries": eateries,
        "reply": f"**Places to eat on {hike['name']}:**\n\n{eateries}\n\n{_RECIPE_OFFER}",
    }


def offer_recipe_node(state: PlanState) -> PlanState:
    return {"stage": "recipe", "reply": _RECIPE_OFFER}


async def cook_node(state: PlanState) -> PlanState:
    raw = await recipe_finder.get_chain().ainvoke(
        {
            "input": recipe_finder.task(
                state.get("dish"),
                state.get("food_preferences"),
                state.get("selected_hike"),
                state.get("weather_summary"),
            )
        }
    )
    recipe = str(raw).strip() or "No recipe generated."
    return {
        "stage": "done",
        "recipe": recipe,
        "reply": f"**For after your hike:**\n\n{recipe}\n\nHave a great hike! 🥾",
    }


def wrap_up_node(state: PlanState) -> PlanState:
    return {
        "stage": "done",
        "reply": "Your hiking day is planned - have a great hike! 🥾 Press ↺ to plan another one.",
    }


def route_after_intake(state: PlanState) -> str:
    stage = state.get("stage", "profile")
    if stage == "profile":
        return "ask_profile" if _missing_profile(state) else "weather"
    if stage == "hikes" and state.get("radius_changed") and not state.get("selected_hike"):
        return "weather"  # "search further" while choosing -> search again
    if stage == "hikes":
        if not state.get("selected_hike"):
            return "ask_hike"
        return "find_food" if state.get("food_preferences") else "ask_food"
    if stage == "food":
        if state.get("skip_food"):
            return "offer_recipe"
        return "find_food" if state.get("food_preferences") else "ask_food"
    if stage == "recipe":
        wants = state.get("wants_recipe")
        if wants is True:
            return "cook"
        return "wrap_up" if wants is False else "offer_recipe"
    return "wrap_up"


def build_graph() -> "CompiledStateGraph[PlanState, None, PlanState, PlanState]":
    graph = StateGraph(PlanState)

    graph.add_node("intake", intake_node)
    graph.add_node("ask_profile", ask_profile_node)
    graph.add_node("weather", weather_node)
    graph.add_node("plan_hikes", plan_hikes_node)
    graph.add_node("ask_hike", ask_hike_node)
    graph.add_node("ask_food", ask_food_node)
    graph.add_node("find_food", find_food_node)
    graph.add_node("offer_recipe", offer_recipe_node)
    graph.add_node("cook", cook_node)
    graph.add_node("wrap_up", wrap_up_node)

    graph.add_edge(START, "intake")
    terminals = ["ask_profile", "ask_hike", "ask_food", "find_food", "offer_recipe", "cook", "wrap_up"]
    graph.add_conditional_edges(
        "intake", route_after_intake, {name: name for name in [*terminals, "weather"]}
    )
    graph.add_edge("weather", "plan_hikes")
    for name in [*terminals, "plan_hikes"]:
        graph.add_edge(name, END)

    return graph.compile()
