"""Unit tests for WeatherPulse Advisor API using monkeypatched Open-Meteo calls."""

import pytest
from app import create_app
import weather_service


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _mock_geocode(city: str):
    lookup = {
        "baku": {"name": "Baku", "country": "Azerbaijan", "latitude": 40.37767, "longitude": 49.89201, "timezone": "Asia/Baku"},
        "istanbul": {"name": "Istanbul", "country": "Türkiye", "latitude": 41.01384, "longitude": 28.94966, "timezone": "Europe/Istanbul"},
        "london": {"name": "London", "country": "United Kingdom", "latitude": 51.50853, "longitude": -0.12574, "timezone": "Europe/London"},
    }
    key = city.strip().lower()
    if key not in lookup:
        raise weather_service.CityNotFoundError(f"City '{city}' not found.")
    return lookup[key]


def _mock_forecast(lat: float, _lon: float, _tz: str = "auto"):
    if lat > 50:  # London
        temp, wind, rain = 9.0, 21.0, 65.0
    elif lat > 40.8:  # Istanbul
        temp, wind, rain = 18.0, 10.0, 10.0
    else:  # Baku
        temp, wind, rain = 14.2, 16.0, 5.0
    return {
        "current": {
            "time": "2026-12-20T18:00",
            "temperature_2m": temp,
            "apparent_temperature": temp - 1.5,
            "relative_humidity_2m": 62,
            "precipitation": 0.0,
            "wind_speed_10m": wind,
            "weather_code": 0 if rain < 20 else 61,
        },
        "hourly": {
            "time": [f"2026-12-20T{h:02d}:00" for h in range(24)],
            "temperature_2m": [round(temp - 2 + (h % 6) * 0.7, 1) for h in range(24)],
            "precipitation_probability": [rain for _ in range(24)],
            "wind_speed_10m": [wind for _ in range(24)],
        },
    }


def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "ok"
    assert len(data["endpoints"]) == 4


def test_weather_baku(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", _mock_geocode)
    monkeypatch.setattr(weather_service, "fetch_forecast", _mock_forecast)
    resp = client.get("/api/weather/Baku")
    assert resp.status_code == 200
    assert resp.get_json()["location"]["name"] == "Baku"


def test_weather_invalid_city(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", _mock_geocode)
    resp = client.get("/api/weather/UnknownXYZ")
    assert resp.status_code == 404
    assert "not found" in resp.get_json()["error"].lower()


def test_analyze_success(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", _mock_geocode)
    monkeypatch.setattr(weather_service, "fetch_forecast", _mock_forecast)
    resp = client.post("/api/weather/analyze", json={"city": "Baku", "activity": "running"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert 0 <= body["analysis"]["comfort_score"] <= 100
    assert "best_3h_window" in body["analysis"]


def test_analyze_invalid_activity(client):
    resp = client.post("/api/weather/analyze", json={"city": "Baku", "activity": "swimming"})
    assert resp.status_code == 400
    assert "activity" in resp.get_json()["error"].lower()


def test_compare_cities(client, monkeypatch):
    monkeypatch.setattr(weather_service, "geocode_city", _mock_geocode)
    monkeypatch.setattr(weather_service, "fetch_forecast", _mock_forecast)
    resp = client.post(
        "/api/weather/compare",
        json={"cities": ["Baku", "Istanbul", "London"], "activity": "travel"},
    )
    assert resp.status_code == 200
    ranking = resp.get_json()["ranking"]
    assert len(ranking) == 3
    assert ranking[0]["rank"] == 1
    assert ranking[0]["city"] == "Istanbul"
