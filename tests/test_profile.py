"""Tests for app/langGraph/profile.py — pure domain logic."""
import pytest

from app.langGraph.profile import hike_filters


def test_moderate_adult_uses_base_band():
    f = hike_filters("moderate", "intermediate", 35)
    assert (f.min_distance_km, f.max_distance_km, f.min_gain_m, f.max_gain_m) == (6.0, 16.0, 300, 900)
    assert f.note is None


def test_beginner_hard_is_capped_to_moderate_with_note():
    f = hike_filters("hard", "beginner", 30)
    assert f.effective_difficulty == "moderate"
    assert f.note
    assert f.max_gain_m < 900


def test_older_hiker_gets_shorter_routes():
    young = hike_filters("hard", "experienced", 30)
    senior = hike_filters("hard", "experienced", 72)
    assert senior.max_distance_km < young.max_distance_km
    assert senior.max_gain_m < young.max_gain_m


def test_child_gets_shorter_routes():
    assert hike_filters("easy", "intermediate", 9).max_distance_km < 10.0


def test_min_never_exceeds_max():
    for d in ("easy", "moderate", "hard"):
        for e in ("beginner", "intermediate", "experienced"):
            for age in (5, 14, 30, 65, 80):
                f = hike_filters(d, e, age)
                assert f.min_distance_km <= f.max_distance_km
                assert f.min_gain_m <= f.max_gain_m


def test_rejects_unknown_values():
    with pytest.raises(ValueError):
        hike_filters("extreme", "beginner", 30)
    with pytest.raises(ValueError):
        hike_filters("easy", "pro", 30)


@pytest.mark.parametrize(
    "requested, expected",
    [(None, 15), (5, 15), (15, 15), (30, 30), (200, 50)],
)
def test_search_radius_defaults_to_15_and_only_grows(requested, expected):
    from app.langGraph.profile import search_radius_km

    assert search_radius_km(requested) == expected
