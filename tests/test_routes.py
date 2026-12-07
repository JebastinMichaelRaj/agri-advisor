import re
from datetime import date

import pytest

from app.errors import WeatherProviderError

URL = "/api/v1/recommendations"


@pytest.mark.parametrize("path", [
    "/", "/weather", "/weather?location=Pune", "/history", "/how-it-works",
    "/static/css/style.css", "/static/js/app.js",
    "/api/v1/health", "/api/v1/options", "/api/v1/crops",
])
def test_pages_load(client, path):
    assert client.get(path).status_code == 200


# -- recommendations API -------------------------------------------------------
def test_create_and_read_back(client, payload):
    response = client.post(URL, json=payload)
    assert response.status_code == 201
    body = response.get_json()
    assert body["recommendations"] and body["weather"]["is_sample"]
    assert "typical kharif" in body["temperature_source"]
    saved = client.get(f"/api/v1/history/{body['id']}").get_json()
    assert saved["recommendations"] == body["recommendations"]


def test_save_false_does_not_store(client, payload):
    response = client.post(URL, json={**payload, "save": False})
    assert response.status_code == 200
    assert response.get_json()["id"] is None
    assert client.get("/api/v1/history").get_json()["total"] == 0


def test_entered_temperature_wins(client, payload):
    body = client.post(URL, json={**payload, "temperature_c": 30}).get_json()
    assert body["temperature_used_c"] == 30
    assert body["temperature_source"] == "entered by you"


def test_sample_forecast_never_drives_scoring(client, payload):
    body = client.post(URL, json={**payload, "location": "Nowhereville"}).get_json()
    assert body["temperature_used_c"] == 28
    assert "generic" in body["temperature_source"]


@pytest.mark.parametrize("change, field", [
    ({"location": ""}, "location"),
    ({"location": "<script>"}, "location"),
    ({"soil_type": "moon"}, "soil_type"),
    ({"season": "monsoon"}, "season"),
    ({"rainfall_mm": -1}, "rainfall_mm"),
    ({"rainfall_mm": "nan"}, "rainfall_mm"),
    ({"rainfall_mm": True}, "rainfall_mm"),
    ({"rainfall_mm": 10 ** 400}, "rainfall_mm"),
    ({"temperature_c": 99}, "temperature_c"),
    ({"irrigation": "lots"}, "irrigation"),
    ({"top_n": 2.5}, "top_n"),
    ({"rainfal": 10}, "rainfal"),
    ({"save": "yes"}, "save"),
])
def test_validation_errors(client, payload, change, field):
    response = client.post(URL, json={**payload, **change})
    assert response.status_code == 422
    assert field in response.get_json()["error"]["details"]


def test_non_latin_place_names_are_accepted(client, payload):
    assert client.post(URL, json={**payload, "location": "पुणे"}).status_code == 201


@pytest.mark.parametrize("kwargs, status", [
    ({"data": "x=1"}, 415),
    ({"data": "{bad", "content_type": "application/json"}, 400),
    ({"json": [1, 2]}, 400),
    ({"data": "x" * 70_000, "content_type": "application/json"}, 413),
])
def test_bad_bodies(client, kwargs, status):
    response = client.post(URL, **kwargs)
    assert response.status_code == status
    assert "error" in response.get_json()


def test_report_survives_weather_outage(app, client, payload, monkeypatch):
    def fail(*args, **kwargs):
        raise WeatherProviderError("Could not reach the weather service.")

    monkeypatch.setattr(app.extensions["weather"], "get_forecast", fail)
    body = client.post(URL, json=payload).get_json()
    assert body["recommendations"] and body["weather"] is None
    page = client.get(f"/history/{body['id']}")
    assert b"Weather suggestions are unavailable" in page.data
    assert client.get("/api/v1/weather?location=Pune").status_code == 502


# -- weather and history API ----------------------------------------------------
def test_weather_endpoint(client):
    body = client.get("/api/v1/weather?location=Pune&days=3").get_json()
    assert len(body["days"]) == 3 and body["suggestions"]


@pytest.mark.parametrize("query", ["", "?location=Pune&days=9", "?location=Pune&days=abc"])
def test_weather_validation(client, query):
    assert client.get(f"/api/v1/weather{query}").status_code == 422


def test_history_pagination_and_delete(client, payload):
    ids = [client.post(URL, json=payload).get_json()["id"] for _ in range(3)]
    listing = client.get("/api/v1/history?per_page=2").get_json()
    assert listing["total"] == 3 and [i["id"] for i in listing["items"]] == ids[::-1][:2]
    assert client.delete(f"/api/v1/history/{ids[0]}").status_code == 204
    assert client.delete(f"/api/v1/history/{ids[0]}").status_code == 404


@pytest.mark.parametrize("path, status", [
    ("/api/v1/history?page=0", 422), ("/api/v1/history?per_page=500", 422),
    ("/api/v1/history/999", 404), ("/api/v1/history/99999999999999999999", 404),
    ("/api/v1/nope", 404),
])
def test_api_errors_are_json(client, path, status):
    response = client.get(path)
    assert response.status_code == status
    assert response.get_json()["error"]["code"]


def test_unexpected_errors_are_hidden(app, client, monkeypatch):
    app.config["TESTING"] = False
    app.config["PROPAGATE_EXCEPTIONS"] = False

    def boom(*args, **kwargs):
        raise RuntimeError("internal detail")

    monkeypatch.setattr(app.extensions["history"], "list", boom)
    response = client.get("/api/v1/history")
    assert response.status_code == 500
    assert b"internal detail" not in response.data


# -- web pages ------------------------------------------------------------------
def test_form_flow(client, payload):
    response = client.post("/recommend", data=payload)
    assert response.status_code == 303
    page = client.get(response.headers["Location"])
    assert b"Recommended crops" in page.data and b"Weather suggestions" in page.data
    assert b"Pune" in client.get("/history").data
    assert b"Pune" in client.get("/").data


def test_form_errors_keep_input(client, payload):
    response = client.post("/recommend", data={**payload, "rainfall_mm": "lots"})
    assert response.status_code == 422
    assert b"Rainfall must be a number" in response.data
    assert b'value="Pune"' in response.data


def test_delete_and_clear(client, payload):
    client.post("/recommend", data=payload)
    client.post("/recommend", data=payload)
    assert client.post("/history/1/delete").status_code == 303
    assert client.post("/history/clear").status_code == 303
    assert b"No saved recommendations" in client.get("/history").data


def test_user_text_is_escaped(client):
    response = client.get("/weather?location=%3Cscript%3Ealert(1)%3C/script%3E")
    assert response.status_code == 422
    assert b"<script>alert(1)" not in response.data


def test_csrf_enforced(app, payload):
    app.config["CSRF_ENABLED"] = True
    client = app.test_client()
    assert client.post("/recommend", data=payload).status_code == 400
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/").data).group(1).decode()
    assert client.post("/recommend", data={**payload, "csrf_token": token}).status_code == 303
    # The JSON API does not need a token.
    assert client.post(URL, json=payload).status_code == 201


def test_security_headers_and_missing_page(client):
    response = client.get("/missing")
    assert response.status_code == 404
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Request-ID"]
