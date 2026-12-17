"""Tests for app/langGraph — LLM chains and MCP agents are fully mocked."""
import json
from contextlib import ExitStack
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.langGraph import HikeGraph
from app.langGraph.skills.hike_planner import parse_hikes

HIKES = [
    {"name": "Kramersteig", "distance_km": 6.0, "gain_m": 1188, "start_lat": 47.49, "start_lon": 11.07, "summary": "Steep."},
    {"name": "Panoramaweg", "distance_km": 9.3, "gain_m": 235, "start_lat": 47.46, "start_lon": 11.04, "summary": "Views."},
]
PROFILE = {"location": "Garmisch", "difficulty": "moderate", "experience": "intermediate", "age": 34}


def _chain(output: str) -> MagicMock:
    chain = MagicMock()
    chain.ainvoke = AsyncMock(return_value=output)
    return chain


def _agent(output: str) -> AsyncMock:
    executor = MagicMock()
    executor.ainvoke = AsyncMock(return_value={"output": output})
    return AsyncMock(return_value=executor)


class Mocks:
    def __init__(self, intake: dict[str, Any] | None = None, hikes_raw: str | None = None) -> None:
        self.intake = _chain(json.dumps(intake or {}))
        self.weather = _agent("Sunny, 18°C")
        self.hikes = _agent(hikes_raw if hikes_raw is not None else json.dumps({"hikes": HIKES}))
        self.food = _agent("- Höllentalangerhütte (hut)")
        self.chef = _chain("Recovery pasta")

    def step(self, message: str, state: dict[str, Any] | None = None) -> dict[str, Any]:
        with ExitStack() as stack:
            stack.enter_context(patch("app.langGraph.skills.intake.get_chain", return_value=self.intake))
            stack.enter_context(patch("app.langGraph.skills.weather.get_agent", self.weather))
            stack.enter_context(patch("app.langGraph.skills.hike_planner.get_agent", self.hikes))
            stack.enter_context(patch("app.langGraph.skills.restaurant_finder.get_agent", self.food))
            stack.enter_context(patch("app.langGraph.skills.recipe_finder.get_chain", return_value=self.chef))
            return HikeGraph().step(message, state or {})


class TestProfileStage:
    def test_asks_for_missing_fields(self):
        m = Mocks(intake={"location": "Garmisch"})
        out = m.step("I want to hike near Garmisch")
        assert out["state"]["stage"] == "profile"
        assert out["state"]["location"] == "Garmisch"
        assert "difficulty" in out["reply"] and "age" in out["reply"]
        m.hikes.assert_not_awaited()

    def test_invalid_values_are_ignored(self):
        m = Mocks(intake={"difficulty": "extreme", "age": 400})
        out = m.step("extreme, 400")
        assert "difficulty" not in out["state"] or out["state"]["difficulty"] is None
        assert out["state"].get("age") is None

    def test_button_answer_skips_llm(self):
        m = Mocks()
        out = m.step("Easy", {"stage": "profile", "location": "Garmisch"})
        assert out["state"]["difficulty"] == "easy"
        m.intake.ainvoke.assert_not_awaited()

    def test_complete_profile_plans_hikes(self):
        m = Mocks(intake=PROFILE)
        out = m.step("moderate near Garmisch, intermediate, 34")
        assert out["state"]["stage"] == "hikes"
        assert [h["name"] for h in out["state"]["hikes"]] == ["Kramersteig", "Panoramaweg"]
        assert out["state"]["weather_summary"] == "Sunny, 18°C"
        assert "1. Kramersteig" in out["reply"]
        task = m.hikes.return_value.ainvoke.await_args.args[0]["input"]
        assert "max_distance_km=16.0" in task and "ferrata=false" in task
        assert "min_gain_m" not in task and "Preferred climb: 300-900 m" in task

    def test_no_hikes_stays_in_profile(self):
        m = Mocks(intake=PROFILE, hikes_raw="sorry, nothing")
        out = m.step("moderate near Nowhere, intermediate, 34")
        assert out["state"]["stage"] == "profile"
        assert "couldn't find" in out["reply"]

    def test_tool_outage_reports_service_unavailable(self):
        m = Mocks(intake=PROFILE, hikes_raw=json.dumps({"hikes": [], "error": "Overpass 502"}))
        out = m.step("moderate near Garmisch, intermediate, 34")
        assert out["state"]["stage"] == "profile"
        assert "temporarily unavailable" in out["reply"]


class TestHikeAndFoodStages:
    def _state(self, **extra: Any) -> dict[str, Any]:
        return {**PROFILE, "stage": "hikes", "hikes": HIKES, **extra}

    def test_pick_by_number_asks_food(self):
        m = Mocks()
        out = m.step("2", self._state())
        assert out["state"]["selected_hike"]["name"] == "Panoramaweg"
        assert out["state"]["stage"] == "food"
        m.intake.ainvoke.assert_not_awaited()

    def test_out_of_range_number_reasks(self):
        out = Mocks().step("7", self._state())
        assert out["state"]["stage"] == "hikes"
        assert "pick a hike" in out["reply"]

    def test_pick_with_known_prefs_goes_straight_to_food(self):
        m = Mocks()
        out = m.step("1", self._state(food_preferences="vegetarian"))
        assert out["state"]["stage"] == "recipe"
        assert "Höllentalangerhütte" in out["reply"]
        task = m.food.return_value.ainvoke.await_args.args[0]["input"]
        assert "47.49" in task and "vegetarian" in task

    def test_food_prefs_find_eateries(self):
        m = Mocks(intake={"food_preferences": "beer garden"})
        out = m.step("a beer garden please", self._state(stage="food", selected_hike=HIKES[0]))
        assert out["state"]["stage"] == "recipe"
        assert out["state"]["eateries"] == "- Höllentalangerhütte (hut)"

    def test_skip_food_offers_recipe(self):
        m = Mocks()
        out = m.step("skip", self._state(stage="food", selected_hike=HIKES[0]))
        assert out["state"]["stage"] == "recipe"
        m.food.assert_not_awaited()


class TestRecipeStage:
    def _state(self) -> dict[str, Any]:
        return {**PROFILE, "stage": "recipe", "selected_hike": HIKES[0], "weather_summary": "Sunny"}

    def test_dish_triggers_recipe(self):
        m = Mocks(intake={"dish": "ramen"})
        out = m.step("I'd love ramen", self._state())
        assert out["state"]["stage"] == "done"
        assert out["state"]["recipe"] == "Recovery pasta"
        assert "ramen" in m.chef.ainvoke.await_args.args[0]["input"]

    def test_surprise_me(self):
        m = Mocks()
        out = m.step("Surprise me", self._state())
        assert out["state"]["recipe"] == "Recovery pasta"

    def test_no_thanks_wraps_up(self):
        m = Mocks()
        out = m.step("no thanks", self._state())
        assert out["state"]["stage"] == "done"
        m.chef.ainvoke.assert_not_awaited()

    def test_message_after_done_restarts_with_profile(self):
        m = Mocks(intake={"location": "Oberstdorf"})
        out = m.step("another one near Oberstdorf", {**self._state(), "stage": "done"})
        assert out["state"]["stage"] == "hikes"
        assert out["state"]["location"] == "Oberstdorf"


@pytest.mark.parametrize(
    "raw, names",
    [
        (json.dumps({"hikes": HIKES}), ["Kramersteig", "Panoramaweg"]),
        ("```json\n" + json.dumps({"hikes": HIKES[:1]}) + "\n```", ["Kramersteig"]),
        (json.dumps({"hikes": [{"name": ""}, {"name": "X", "gain_m": "n/a"}]}), ["X"]),
        ("not json", []),
    ],
)
def test_parse_hikes(raw: str, names: list[str]):
    assert [h["name"] for h in parse_hikes(raw)] == names


class TestMapLinks:
    def test_trailhead_and_route_links(self):
        from app.langGraph.skills.hike_planner import format_hike

        hike = {**HIKES[0], "osm_relation_id": 10109715}
        text = format_hike(1, hike)  # type: ignore[arg-type]
        assert "https://www.google.com/maps/search/?api=1&query=47.49,11.07" in text
        assert "https://www.openstreetmap.org/relation/10109715" in text
        assert "https://hiking.waymarkedtrails.org/#route?id=10109715" in text

    def test_composed_loop_gets_only_trailhead_link(self):
        from app.langGraph.skills.hike_planner import format_hike

        text = format_hike(1, HIKES[1])  # type: ignore[arg-type]
        assert "google.com/maps" in text and "openstreetmap.org/relation" not in text

    def test_no_coordinates_no_links(self):
        from app.langGraph.skills.hike_planner import format_hike

        hike = {**HIKES[0], "start_lat": None, "start_lon": 999.0}
        assert "](" not in format_hike(1, hike)  # type: ignore[arg-type]

    @pytest.mark.parametrize("value, expected", [(10109715, 10109715), ("223215", 223215), (None, None), ("n/a", None), (-5, None)])
    def test_relation_id_parsing(self, value, expected):
        raw = json.dumps({"hikes": [{"name": "X", "osm_relation_id": value}]})
        assert parse_hikes(raw)[0]["osm_relation_id"] == expected


class TestSearchRadius:
    def test_default_search_is_15_km_single_fast_call(self):
        m = Mocks(intake=PROFILE)
        out = m.step("moderate near Garmisch, intermediate, 34")
        task = m.hikes.return_value.ainvoke.await_args.args[0]["input"]
        assert "place_radius_km=15" in task and "near_misses=false" in task
        assert "within 15 km" in out["reply"]
        assert out["state"].get("search_radius_km") is None

    def test_asking_for_more_widens_search(self):
        m = Mocks(intake={**PROFILE, "radius_km": 30})
        out = m.step("moderate near Garmisch, intermediate, 34, search 30 km")
        task = m.hikes.return_value.ainvoke.await_args.args[0]["input"]
        assert "place_radius_km=30" in task
        assert out["state"]["search_radius_km"] == 30

    def test_asking_for_less_keeps_15(self):
        m = Mocks(intake={**PROFILE, "radius_km": 5})
        m.step("moderate near Garmisch, intermediate, 34, within 5 km")
        task = m.hikes.return_value.ainvoke.await_args.args[0]["input"]
        assert "place_radius_km=15" in task

    def test_search_further_while_choosing_searches_again(self):
        m = Mocks(intake={"radius_km": 40})
        out = m.step("none of these, search 40 km", {**PROFILE, "stage": "hikes", "hikes": HIKES})
        task = m.hikes.return_value.ainvoke.await_args.args[0]["input"]
        assert "place_radius_km=40" in task
        assert out["state"]["stage"] == "hikes"

    def test_no_results_suggests_searching_further(self):
        m = Mocks(intake=PROFILE, hikes_raw=json.dumps({"hikes": []}))
        out = m.step("moderate near Garmisch, intermediate, 34")
        assert "within 15 km" in out["reply"] and "search 30 km" in out["reply"]

    def test_radius_kept_after_restart(self):
        m = Mocks(intake={"location": "Oberstdorf"})
        out = m.step("another near Oberstdorf", {**PROFILE, "stage": "done", "search_radius_km": 30})
        task = m.hikes.return_value.ainvoke.await_args.args[0]["input"]
        assert "place_radius_km=30" in task and out["state"]["search_radius_km"] == 30


def test_hike_finder_env_disables_loop_composition():
    from app.langGraph.config import _hike_finder_env

    assert _hike_finder_env()["HIKE_AREA_LOOPS"] == "0"
