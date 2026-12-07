import logging

import pytest
import requests

from app.errors import LocationNotFoundError, WeatherProviderError
from app.services.models import DailyForecast, Forecast
from app.services.suggestions import build_suggestions
from app.services.weather import build_weather_service
from app.services.weather.mock import MockWeatherProvider
from app.services.weather.openweathermap import OpenWeatherMapProvider

from .conftest import TODAY

SECRET = "test-key-do-not-leak"
CONFIG = {"WEATHER_PROVIDER": "auto", "OPENWEATHER_API_KEY": "",
          "WEATHER_TIMEOUT_SECONDS": 1, "WEATHER_CACHE_SECONDS": 60}


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


class FakeSession:
    """Stands in for requests.Session so no test touches the network."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, params, timeout):
        self.calls.append((url, params))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def day(**changes):
    values = dict(date="2026-07-15", temp_min_c=20, temp_max_c=29, humidity_pct=60,
                  rainfall_mm=2, rain_probability=0.2, wind_kmh=10, condition="Cloudy")
    values.update(changes)
    return DailyForecast(**values)


def categories(*days):
    return {s["category"] for s in build_suggestions(Forecast("x", "test", True, days))}


# -- mock provider and service ----------------------------------------------
def test_mock_is_deterministic_and_flagged(reference):
    provider = MockWeatherProvider(reference, clock=lambda: TODAY)
    first = provider.get_forecast("Pune", 5)
    assert first == provider.get_forecast("Pune", 5)
    assert first.is_sample and len(first.days) == 5
    assert first.days[0].date == TODAY.isoformat()
    assert all(d.temp_min_c < d.temp_max_c and d.rainfall_mm >= 0 for d in first.days)


def test_mock_accepts_unknown_places(reference):
    assert MockWeatherProvider(reference).get_forecast("Nowhereville", 2).location == "Nowhereville"


@pytest.mark.parametrize("name, found", [
    ("pune", True), ("Pune, IN", True), ("Pune, Maharashtra, India", True),
    ("Pune, US", False), ("Punex", False),
])
def test_location_matching(reference, name, found):
    assert (reference.find_location(name) is not None) is found


@pytest.mark.parametrize("provider, key, expected", [
    ("auto", "", "mock"), ("auto", SECRET, "openweathermap"), ("mock", SECRET, "mock"),
])
def test_provider_selection(reference, provider, key, expected):
    config = {**CONFIG, "WEATHER_PROVIDER": provider, "OPENWEATHER_API_KEY": key}
    assert build_weather_service(config, reference).provider_name == expected


@pytest.mark.parametrize("provider", ["openweathermap", "typo"])
def test_bad_configuration_fails_fast(reference, provider):
    with pytest.raises(ValueError):
        build_weather_service({**CONFIG, "WEATHER_PROVIDER": provider}, reference)


def test_service_caches_by_location(reference):
    service = build_weather_service(CONFIG, reference, clock=lambda: TODAY)
    calls = []
    original = service.provider.get_forecast
    service.provider.get_forecast = lambda *a: calls.append(a) or original(*a)
    assert len(service.get_forecast("Pune", 2).days) == 2
    assert len(service.get_forecast("PUNE", 5).days) == 5
    assert len(calls) == 1


# -- live provider (faked HTTP) ----------------------------------------------
def slot(timestamp, temp, rain=None, pop=0.0, wind=2.0):
    data = {"dt": timestamp, "main": {"temp_min": temp, "temp_max": temp + 1, "humidity": 70},
            "weather": [{"main": "Rain"}], "wind": {"speed": wind}, "pop": pop}
    if rain is not None:
        data["rain"] = {"3h": rain}
    return data


def test_openweathermap_aggregates_by_local_day():
    # 18:00 and 21:00 UTC on 15 July. At UTC+5:30 these are 23:30 on the 15th
    # and 02:30 on the 16th, so they must land on different days.
    base = 1784138400
    body = {"city": {"timezone": 19800}, "list": [slot(base, 24, 3.0, 0.4), slot(base + 10800, 22, 5.0, 0.9, 10)]}
    session = FakeSession(FakeResponse(200, [{"name": "Pune", "country": "IN", "lat": 1, "lon": 2}]),
                          FakeResponse(200, body))
    forecast = OpenWeatherMapProvider(SECRET, session=session).get_forecast("Pune", 5)
    assert [d.date for d in forecast.days] == ["2026-07-15", "2026-07-16"]
    assert forecast.days[1].rainfall_mm == 5.0
    assert forecast.days[1].wind_kmh == 36.0
    assert forecast.is_sample is False
    assert forecast.location == "Pune, IN"
    assert session.calls[1][1]["units"] == "metric"


def test_openweathermap_unknown_location():
    provider = OpenWeatherMapProvider(SECRET, session=FakeSession(FakeResponse(200, [])))
    with pytest.raises(LocationNotFoundError):
        provider.get_forecast("Atlantis", 5)


@pytest.mark.parametrize("response", [
    FakeResponse(401, {}), FakeResponse(429, {}), FakeResponse(500, {}),
    FakeResponse(200, ValueError("not json")), FakeResponse(200, [{"unexpected": 1}]),
    requests.ConnectionError(f"https://example.invalid/?appid={SECRET}"),
])
def test_openweathermap_errors_never_leak_the_key(response, caplog):
    provider = OpenWeatherMapProvider(SECRET, session=FakeSession(response))
    with caplog.at_level(logging.DEBUG), pytest.raises(WeatherProviderError) as caught:
        provider.get_forecast("Pune", 5)
    assert SECRET not in caplog.text
    assert SECRET not in caught.value.message


# -- suggestion rules ---------------------------------------------------------
def test_calm_weather_is_favourable():
    assert categories(day()) == {"general"}


@pytest.mark.parametrize("changes, expected", [
    ({"rainfall_mm": 60}, "drainage"),
    ({"rain_probability": 0.8}, "spraying"),
    ({"rainfall_mm": 0, "temp_max_c": 33}, "irrigation"),
    ({"temp_max_c": 40}, "heat"),
    ({"temp_min_c": 3}, "cold"),
    ({"humidity_pct": 90}, "disease"),
    ({"wind_kmh": 35}, "wind"),
])
def test_each_rule_fires(changes, expected):
    assert expected in categories(day(**changes))


def test_warnings_come_first():
    result = build_suggestions(Forecast("x", "test", True, (day(wind_kmh=35, temp_max_c=40),)))
    assert result[0]["severity"] == "warning"
