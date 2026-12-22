"""Service layer for Open-Meteo geocoding, live weather, and analytics."""

from __future__ import annotations

from typing import Any
import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
REQUEST_TIMEOUT_SEC = 8

ALLOWED_ACTIVITIES = ("outdoor", "walking", "running", "travel")

ACTIVITY_PROFILES: dict[str, dict[str, float]] = {
    "outdoor": {"ideal_temp": 21.0, "temp_penalty": 2.4, "wind_threshold": 20.0, "wind_penalty": 1.1, "rain_weight": 0.45},
    "walking": {"ideal_temp": 19.0, "temp_penalty": 2.2, "wind_threshold": 22.0, "wind_penalty": 0.9, "rain_weight": 0.50},
    "running": {"ideal_temp": 14.0, "temp_penalty": 2.8, "wind_threshold": 18.0, "wind_penalty": 1.3, "rain_weight": 0.40},
    "travel":  {"ideal_temp": 20.0, "temp_penalty": 1.8, "wind_threshold": 28.0, "wind_penalty": 0.7, "rain_weight": 0.35},
}

WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
}


class CityNotFoundError(Exception):
    """Raised when geocoding finds no match for the requested city."""


class ExternalAPIError(Exception):
    """Raised when an upstream Open-Meteo request fails or times out."""


def _safe_get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT_SEC)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise ExternalAPIError(f"Open-Meteo request failed: {exc}") from exc
    except ValueError as exc:
        raise ExternalAPIError("Open-Meteo returned invalid JSON.") from exc


def geocode_city(city: str) -> dict[str, Any]:
    data = _safe_get_json(
        GEOCODING_URL,
        {"name": city.strip(), "count": 1, "language": "en", "format": "json"},
    )
    results = data.get("results") or []
    if not results:
        raise CityNotFoundError(f"City '{city.strip()}' not found.")

    top = results[0]
    return {
        "name": top["name"],
        "country": top.get("country", "Unknown"),
        "latitude": round(float(top["latitude"]), 5),
        "longitude": round(float(top["longitude"]), 5),
        "timezone": top.get("timezone", "UTC"),
    }


def fetch_forecast(latitude: float, longitude: float, timezone: str = "auto") -> dict[str, Any]:
    return _safe_get_json(
        FORECAST_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "hourly": "temperature_2m,precipitation_probability,wind_speed_10m",
            "forecast_days": 2,
            "timezone": timezone,
        },
    )


def calculate_comfort_score(
    temp_c: float,
    wind_kmh: float,
    rain_prob_pct: float,
    activity: str = "outdoor",
) -> int:
    profile = ACTIVITY_PROFILES[activity]
    score = 100.0
    score -= abs(temp_c - profile["ideal_temp"]) * profile["temp_penalty"]
    if wind_kmh > profile["wind_threshold"]:
        score -= (wind_kmh - profile["wind_threshold"]) * profile["wind_penalty"]
    score -= max(0.0, min(100.0, rain_prob_pct)) * profile["rain_weight"]
    return int(max(0, min(100, round(score))))


def classify_suitability(score: int) -> str:
    if score >= 80:
        return "Ideal"
    if score >= 60:
        return "Moderate"
    if score >= 40:
        return "Challenging"
    return "Poor"


def build_clothing_advice(temp_c: float, wind_kmh: float, max_rain_pct: float) -> list[str]:
    advice: list[str] = []
    if temp_c < 5:
        advice.append("Wear a heavy coat, gloves, and warm layers.")
    elif temp_c < 14:
        advice.append("Wear a jacket or sweater with light layering.")
    elif temp_c < 24:
        advice.append("Comfortable light clothing is recommended.")
    else:
        advice.append("Wear breathable fabrics and stay hydrated.")

    if wind_kmh >= 25:
        advice.append("Bring a windbreaker due to strong gusts.")
    if max_rain_pct >= 50:
        advice.append("Carry an umbrella or waterproof jacket.")
    return advice


def get_city_weather(city: str) -> dict[str, Any]:
    location = geocode_city(city)
    forecast = fetch_forecast(location["latitude"], location["longitude"], location["timezone"])
    current = forecast.get("current", {})
    code = int(current.get("weather_code", 0))

    return {
        "location": location,
        "current_weather": {
            "time": current.get("time"),
            "temperature_c": current.get("temperature_2m"),
            "feels_like_c": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "precipitation_mm": current.get("precipitation", 0.0),
            "wind_speed_kmh": current.get("wind_speed_10m"),
            "weather_code": code,
            "condition": WMO_WEATHER_CODES.get(code, "Unknown"),
        },
    }


def _find_best_3h_window(
    times: list[str],
    temps: list[float],
    rains: list[float],
    winds: list[float],
    activity: str,
) -> dict[str, Any]:
    best: dict[str, Any] | None = None
    limit = max(0, min(len(times), len(temps), len(rains), len(winds)) - 2)
    for idx in range(limit):
        avg_t = round(sum(temps[idx : idx + 3]) / 3.0, 1)
        avg_r = round(sum(rains[idx : idx + 3]) / 3.0, 1)
        avg_w = round(sum(winds[idx : idx + 3]) / 3.0, 1)
        win_score = calculate_comfort_score(avg_t, avg_w, avg_r, activity)
        if best is None or win_score > best["window_comfort_score"]:
            best = {
                "start_time": times[idx],
                "end_time": times[idx + 2],
                "avg_temp_c": avg_t,
                "avg_wind_kmh": avg_w,
                "avg_rain_probability_pct": avg_r,
                "window_comfort_score": win_score,
            }
    return best or {}


def analyze_city_weather(city: str, activity: str = "outdoor") -> dict[str, Any]:
    location = geocode_city(city)
    forecast = fetch_forecast(location["latitude"], location["longitude"], location["timezone"])
    current = forecast.get("current", {})
    hourly = forecast.get("hourly", {})

    times = (hourly.get("time") or [])[:24]
    temps = [float(x) for x in (hourly.get("temperature_2m") or [])[:24]]
    rains = [float(x) for x in (hourly.get("precipitation_probability") or [])[:24]]
    winds = [float(x) for x in (hourly.get("wind_speed_10m") or [])[:24]]

    if not temps:
        raise ExternalAPIError("Hourly forecast data is unavailable.")

    curr_temp = float(current.get("temperature_2m", temps[0]))
    curr_wind = float(current.get("wind_speed_10m", winds[0]))
    avg_rain = round(sum(rains) / len(rains), 1) if rains else 0.0
    max_rain = max(rains) if rains else 0.0

    comfort = calculate_comfort_score(curr_temp, curr_wind, avg_rain, activity)
    best_window = _find_best_3h_window(times, temps, rains, winds, activity)

    return {
        "location": location,
        "activity": activity,
        "summary_24h": {
            "min_temp_c": round(min(temps), 1),
            "max_temp_c": round(max(temps), 1),
            "avg_temp_c": round(sum(temps) / len(temps), 1),
            "avg_rain_probability_pct": avg_rain,
            "max_rain_probability_pct": max_rain,
            "avg_wind_kmh": round(sum(winds) / len(winds), 1) if winds else 0.0,
        },
        "analysis": {
            "comfort_score": comfort,
            "suitability": classify_suitability(comfort),
            "best_3h_window": best_window,
            "clothing_advice": build_clothing_advice(curr_temp, curr_wind, max_rain),
        },
    }


def compare_cities(cities: list[str], activity: str = "travel") -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    for city in cities:
        details = analyze_city_weather(city, activity=activity)
        live = get_city_weather(city)["current_weather"]
        entries.append(
            {
                "city": details["location"]["name"],
                "country": details["location"]["country"],
                "temperature_c": live["temperature_c"],
                "condition": live["condition"],
                "comfort_score": details["analysis"]["comfort_score"],
                "suitability": details["analysis"]["suitability"],
            }
        )

    entries.sort(key=lambda item: (-item["comfort_score"], item["city"]))
    for rank, item in enumerate(entries, start=1):
        item["rank"] = rank

    return {
        "activity": activity,
        "compared_count": len(entries),
        "best_city": entries[0]["city"] if entries else None,
        "ranking": entries,
    }
