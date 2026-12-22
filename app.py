"""Flask REST API entry point for WeatherPulse Advisor API."""

from __future__ import annotations

from flask import Flask, jsonify, request

from weather_service import (
    ALLOWED_ACTIVITIES,
    CityNotFoundError,
    ExternalAPIError,
    analyze_city_weather,
    compare_cities,
    get_city_weather,
)


def create_app() -> Flask:
    app = Flask(__name__)

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify(
            {
                "service": "WeatherPulse Advisor API",
                "status": "ok",
                "external_api": "Open-Meteo (no API key required)",
                "endpoints": [
                    "GET /api/health",
                    "GET /api/weather/<city>",
                    "POST /api/weather/analyze",
                    "POST /api/weather/compare",
                ],
            }
        ), 200

    @app.route("/api/weather/<city>", methods=["GET"])
    def current_weather(city: str):
        if not city or not city.strip():
            return jsonify({"error": "City name is required"}), 400
        try:
            result = get_city_weather(city)
            return jsonify(result), 200
        except CityNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except ExternalAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.route("/api/weather/analyze", methods=["POST"])
    def analyze():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid JSON body"}), 400

        city = str(payload.get("city", "")).strip()
        activity = str(payload.get("activity", "outdoor")).strip().lower()

        if not city:
            return jsonify({"error": "Field 'city' is required"}), 400
        if activity not in ALLOWED_ACTIVITIES:
            return (
                jsonify(
                    {
                        "error": (
                            "Invalid 'activity'. Allowed values: "
                            + ", ".join(ALLOWED_ACTIVITIES)
                        )
                    }
                ),
                400,
            )

        try:
            result = analyze_city_weather(city, activity=activity)
            return jsonify(result), 200
        except CityNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except ExternalAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.route("/api/weather/compare", methods=["POST"])
    def compare():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid JSON body"}), 400

        raw_cities = payload.get("cities")
        activity = str(payload.get("activity", "travel")).strip().lower()

        if not isinstance(raw_cities, list):
            return jsonify({"error": "Field 'cities' must be a JSON list"}), 400
        if activity not in ALLOWED_ACTIVITIES:
            return (
                jsonify(
                    {
                        "error": (
                            "Invalid 'activity'. Allowed values: "
                            + ", ".join(ALLOWED_ACTIVITIES)
                        )
                    }
                ),
                400,
            )

        cleaned = []
        seen = set()
        for entry in raw_cities:
            if not isinstance(entry, str) or not entry.strip():
                return jsonify({"error": "All city names must be non-empty strings"}), 400
            normalized = entry.strip()
            key = normalized.lower()
            if key not in seen:
                seen.add(key)
                cleaned.append(normalized)

        if not (2 <= len(cleaned) <= 5):
            return jsonify({"error": "Provide between 2 and 5 unique cities"}), 400

        try:
            result = compare_cities(cleaned, activity=activity)
            return jsonify(result), 200
        except CityNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except ExternalAPIError as exc:
            return jsonify({"error": str(exc)}), 502

    @app.errorhandler(400)
    def bad_request(_error):
        return jsonify({"error": "Bad request"}), 400

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def server_error(_error):
        return jsonify({"error": "Internal server error"}), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
