"""Chooses a provider from configuration and caches its forecasts."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import date

from ..models import Forecast
from ..reference_data import ReferenceData
from .base import WeatherProvider
from .mock import MockWeatherProvider
from .openweathermap import OpenWeatherMapProvider

MAX_FORECAST_DAYS = 5
MAX_CACHE_ENTRIES = 256


class WeatherService:
    def __init__(self, provider: WeatherProvider, cache_seconds: int = 600,
                 clock: Callable[[], date] | None = None):
        self.provider = provider
        self.cache_seconds = cache_seconds
        self.clock = clock or date.today
        self._cache: dict[str, tuple[float, Forecast]] = {}
        self._lock = threading.Lock()  # Waitress serves requests on threads

    @property
    def provider_name(self) -> str:
        return self.provider.name

    def get_forecast(self, location: str, days: int = MAX_FORECAST_DAYS) -> Forecast:
        # Always fetch the full range so one cache entry serves any `days`.
        key = f"{location.strip().lower()}|{self.clock().isoformat()}"
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
        if hit and now - hit[0] < self.cache_seconds:
            forecast = hit[1]
        else:
            # Failures raise and are not cached. There is intentionally no
            # silent fallback from live data to sample data.
            forecast = self.provider.get_forecast(location, MAX_FORECAST_DAYS)
            with self._lock:
                if len(self._cache) >= MAX_CACHE_ENTRIES:
                    self._cache.clear()
                self._cache[key] = (now, forecast)
        return Forecast(forecast.location, forecast.provider, forecast.is_sample, forecast.days[:days])


def build_weather_service(config: dict, reference: ReferenceData,
                          clock: Callable[[], date] | None = None) -> WeatherService:
    choice = config["WEATHER_PROVIDER"]
    key = config.get("OPENWEATHER_API_KEY", "")
    if choice == "auto":
        choice = "openweathermap" if key else "mock"

    if choice == "mock":
        provider: WeatherProvider = MockWeatherProvider(reference, clock=clock)
    elif choice == "openweathermap":
        provider = OpenWeatherMapProvider(key, timeout=config["WEATHER_TIMEOUT_SECONDS"])
    else:
        raise ValueError(f"Unknown WEATHER_PROVIDER '{choice}'. Use auto, mock or openweathermap.")

    return WeatherService(provider, config["WEATHER_CACHE_SECONDS"], clock=clock)
