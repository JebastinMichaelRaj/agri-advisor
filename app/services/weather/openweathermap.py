"""Live provider: OpenWeatherMap Geocoding API + 5 day / 3 hour forecast."""
from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import requests

from ...errors import LocationNotFoundError, WeatherProviderError
from ..models import DailyForecast, Forecast
from .base import WeatherProvider

logger = logging.getLogger(__name__)

GEOCODE_URL = "https://api.openweathermap.org/geo/1.0/direct"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"


class OpenWeatherMapProvider(WeatherProvider):
    name = "openweathermap"

    def __init__(self, api_key: str, timeout: float = 8, session: requests.Session | None = None):
        if not api_key:
            raise ValueError("OPENWEATHER_API_KEY is required for the openweathermap provider.")
        self._api_key = api_key
        self.timeout = timeout
        self.session = session or requests.Session()

    def _get(self, url: str, params: dict):
        # Request errors embed the full URL, which includes the API key, so the
        # exception text is deliberately never logged or chained.
        try:
            response = self.session.get(
                url, params={**params, "appid": self._api_key}, timeout=self.timeout
            )
        except requests.RequestException as exc:
            logger.error("Weather request failed: %s", type(exc).__name__)
            raise WeatherProviderError("Could not reach the weather service.") from None

        if response.status_code == 401:
            logger.error("Weather service rejected the API key (HTTP 401).")
            raise WeatherProviderError("The weather service rejected the configured API key.")
        if response.status_code == 429:
            raise WeatherProviderError("Weather service rate limit reached. Try again later.")
        if response.status_code != 200:
            logger.error("Weather service returned HTTP %s", response.status_code)
            raise WeatherProviderError("The weather service returned an error.")
        try:
            return response.json()
        except ValueError:
            raise WeatherProviderError("The weather service sent an unreadable response.") from None

    def get_forecast(self, location: str, days: int) -> Forecast:
        matches = self._get(GEOCODE_URL, {"q": location, "limit": 1})
        if not matches:
            raise LocationNotFoundError(f"No place called '{location}' was found.")
        try:
            place = matches[0]
            data = self._get(FORECAST_URL, {"lat": place["lat"], "lon": place["lon"], "units": "metric"})
            daily = self._aggregate(data)[:days]
            label = ", ".join(p for p in (place.get("name"), place.get("state"), place.get("country")) if p)
        except (KeyError, IndexError, TypeError, AttributeError):
            logger.error("Weather response did not have the expected shape.")
            raise WeatherProviderError("The weather service sent an unexpected response.") from None
        if not daily:
            raise WeatherProviderError("The weather service returned no forecast.")
        return Forecast(location=label or location, provider=self.name, is_sample=False, days=tuple(daily))

    @staticmethod
    def _aggregate(data: dict) -> list[DailyForecast]:
        """Combine 3-hour slots into calendar days in the location's time zone.

        The first and last day can be partial, so their totals may be low.
        """
        offset = timedelta(seconds=data.get("city", {}).get("timezone", 0))
        buckets: dict[str, list] = defaultdict(list)
        for slot in data["list"]:
            local = datetime.fromtimestamp(slot["dt"], tz=timezone.utc) + offset
            buckets[local.date().isoformat()].append(slot)

        result = []
        for day, slots in sorted(buckets.items()):
            result.append(DailyForecast(
                date=day,
                temp_min_c=round(min(s["main"]["temp_min"] for s in slots), 1),
                temp_max_c=round(max(s["main"]["temp_max"] for s in slots), 1),
                humidity_pct=round(sum(s["main"]["humidity"] for s in slots) / len(slots)),
                rainfall_mm=round(sum(s.get("rain", {}).get("3h", 0) for s in slots), 1),
                rain_probability=round(max(s.get("pop", 0) for s in slots), 2),
                wind_kmh=round(max(s.get("wind", {}).get("speed", 0) for s in slots) * 3.6, 1),
                condition=Counter(s["weather"][0]["main"] for s in slots).most_common(1)[0][0],
            ))
        return result
