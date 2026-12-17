"""Tests for app/api/main.py — the HikeGraph orchestrator is mocked."""
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_step_calls_graph_with_default_state():
    mock = AsyncMock(return_value={"reply": "How old are you?", "state": {"stage": "profile", "location": "Garmisch"}})
    with patch("app.api.main.hike_graph.astep", mock):
        res = client.post("/api/step", json={"message": "hike near Garmisch"})
    assert res.status_code == 200
    body = res.json()
    assert body["reply"] == "How old are you?"
    assert body["state"]["location"] == "Garmisch"
    assert body["state"]["hikes"] == []
    message, state = mock.await_args.args
    assert message == "hike near Garmisch"
    assert state["stage"] == "profile"


def test_step_passes_client_state_through():
    hike = {"name": "Kramersteig", "distance_km": 6.0, "gain_m": 1188}
    mock = AsyncMock(return_value={"reply": "ok", "state": {"stage": "food", "selected_hike": hike}})
    with patch("app.api.main.hike_graph.astep", mock):
        res = client.post(
            "/api/step",
            json={"message": "1", "state": {"stage": "hikes", "hikes": [hike], "age": 40}},
        )
    assert res.json()["state"]["selected_hike"]["name"] == "Kramersteig"
    _, state = mock.await_args.args
    assert state["hikes"][0]["name"] == "Kramersteig" and state["age"] == 40


def test_step_rejects_empty_message():
    assert client.post("/api/step", json={"message": ""}).status_code == 422


def test_step_rejects_invalid_state():
    res = client.post("/api/step", json={"message": "hi", "state": {"stage": "teleport"}})
    assert res.status_code == 422
    res = client.post("/api/step", json={"message": "hi", "state": {"age": 500}})
    assert res.status_code == 422
