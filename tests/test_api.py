"""Tests for app/api/main.py — the RecipeGraph orchestrator is mocked."""
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_extract_calls_graph():
    mock = AsyncMock(return_value={"item_name": "ramen", "place": "Tokyo"})
    with patch("app.api.main.recipe_graph.aextract_item_place", mock):
        res = client.post("/api/extract", json={"text": "ramen in Tokyo"})
    assert res.status_code == 200
    assert res.json() == {"item_name": "ramen", "place": "Tokyo"}
    mock.assert_awaited_once_with("ramen in Tokyo", default_city="Munich")


def test_extract_rejects_empty_text():
    assert client.post("/api/extract", json={"text": ""}).status_code == 422


def test_run_clarification():
    payload = {
        "item_name": "pizza",
        "place": "Berlin",
        "action": None,
        "weather": {"conditions": "Sunny"},
        "clarification_needed": True,
        "supervisor_prompt": "order or prepare?",
    }
    mock = AsyncMock(return_value=payload)
    with patch("app.api.main.recipe_graph.arun", mock):
        res = client.post("/api/run", json={"item_name": "pizza", "place": "Berlin"})
    assert res.status_code == 200
    body = res.json()
    assert body["clarification_needed"] is True
    assert body["supervisor_prompt"] == "order or prepare?"
    mock.assert_awaited_once_with(item_name="pizza", place="Berlin", action=None)


def test_run_prepare_returns_recipe():
    payload = {
        "item_name": "soup",
        "place": "Oslo",
        "action": "prepare",
        "weather": {"conditions": "Cold"},
        "clarification_needed": False,
        "recipe": "Hot soup",
    }
    with patch("app.api.main.recipe_graph.arun", AsyncMock(return_value=payload)):
        res = client.post("/api/run", json={"item_name": "soup", "place": "Oslo", "action": "prepare"})
    assert res.json()["recipe"] == "Hot soup"


def test_run_rejects_unknown_action():
    res = client.post("/api/run", json={"item_name": "soup", "action": "teleport"})
    assert res.status_code == 422
