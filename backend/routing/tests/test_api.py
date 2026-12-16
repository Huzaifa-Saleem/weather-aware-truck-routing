from datetime import datetime, timedelta, timezone

import pytest
from rest_framework.test import APIClient

from routing.services import planner, providers


@pytest.fixture
def client():
    return APIClient()


def body(**over):
    b = {
        "origin": {"lat": 41.88, "lng": -87.63, "label": "Chicago"},
        "destination": {"lat": 35.15, "lng": -90.05, "label": "Memphis"},
        "departure": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        "load_lb": 38000,
        "interval_mi": 25,
    }
    b.update(over)
    return b


def test_rejects_past_departure(client):
    r = client.post("/api/plan", body(departure="2020-01-01T00:00:00Z"), format="json")
    assert r.status_code == 400
    assert "departure" in r.json()


def test_rejects_departure_beyond_forecast(client):
    far = (datetime.now(timezone.utc) + timedelta(days=9)).isoformat()
    r = client.post("/api/plan", body(departure=far), format="json")
    assert r.status_code == 400


def test_rejects_unknown_interval(client):
    r = client.post("/api/plan", body(interval_mi=15), format="json")
    assert r.status_code == 400
    assert "interval_mi" in r.json()


def test_rejects_same_origin_and_destination(client):
    same = {"lat": 41.88, "lng": -87.63}
    r = client.post("/api/plan", body(origin=same, destination=same), format="json")
    assert r.status_code == 400


def test_valid_request_reaches_planner(client, monkeypatch):
    seen = {}

    def fake_plan(trip):
        seen["trip"] = trip
        return {"ok": True}

    monkeypatch.setattr(planner, "plan", fake_plan)
    r = client.post("/api/plan", body(), format="json")
    assert r.status_code == 200
    t = seen["trip"]
    assert t.origin == (-87.63, 41.88)  # (lng, lat) order inside the service layer
    assert t.interval_mi == 25 and t.load_lb == 38000


def test_weather_rate_limit_maps_to_429(client, monkeypatch):
    def boom(trip):
        raise providers.WeatherRateLimited("slow down")

    monkeypatch.setattr(planner, "plan", boom)
    r = client.post("/api/plan", body(), format="json")
    assert r.status_code == 429
    assert r.json()["detail"] == "slow down"
