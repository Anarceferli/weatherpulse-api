# WeatherPulse Advisor API (Flask + Open-Meteo)

RESTful API built with Python Flask and integrated with the free, keyless [Open-Meteo](https://open-meteo.com/) Geocoding and Forecast APIs.

## Endpoints

| Method | Endpoint | Description | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Service health check and endpoint list | `200` |
| `GET` | `/api/weather/<city>` | Geocodes city and returns live weather JSON | `200`, `400`, `404`, `502` |
| `POST` | `/api/weather/analyze` | 24h forecast summary, comfort score (0-100), clothing advice, and best 3-hour window | `200`, `400`, `404`, `502` |
| `POST` | `/api/weather/compare` | Fetches 2-5 unique cities and ranks them by activity-weighted comfort score | `200`, `400`, `404`, `502` |

## Local Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

The API runs on `http://127.0.0.1:5000`.

## Running Tests

```bash
pytest -v
```
