"""Offline sample data so the project runs without any API key.

Values are generated from the monthly figures in locations.json with a small,
repeatable variation: the same location and date always give the same result.
THIS IS NOT REAL WEATHER and every response is flagged with is_sample=True.
"""
from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from datetime import date, timedelta

from ..models import DailyForecast, Forecast
from ..reference_data import ReferenceData
from .base import WeatherProvider

# Used for places that are not in locations.json.
GENERIC_PROFILE = {
    "tmin_c": [12, 14, 18, 22, 25, 25, 24, 24, 23, 21, 16, 13],
    "tmax_c": [27, 29, 33, 36, 38, 35, 31, 31, 32, 32, 30, 27],
    "rain_mm": [10, 12, 15, 20, 40, 150, 250, 230, 160, 70, 20, 10],
    "humidity_pct": [60, 55, 45, 40, 45, 65, 80, 82, 78, 68, 62, 60],
}


class MockWeatherProvider(WeatherProvider):
    name = "mock"

    def __init__(self, reference: ReferenceData, clock: Callable[[], date] | None = None):
        self.reference = reference
        self.clock = clock or date.today

    def get_forecast(self, location: str, days: int) -> Forecast:
        known = self.reference.find_location(location)
        profile = known or GENERIC_PROFILE
        start = self.clock()
        return Forecast(
            location=known["name"] if known else location,
            provider=self.name,
            is_sample=True,
            days=tuple(
                self._day(location, profile, start + timedelta(days=offset))
                for offset in range(days)
            ),
        )

    @staticmethod
    def _day(location: str, profile: dict, day: date) -> DailyForecast:
        seed = hashlib.sha256(f"{location.lower()}|{day.isoformat()}".encode()).hexdigest()
        rng = random.Random(seed)
        month = day.month - 1
        monthly_rain = profile["rain_mm"][month]

        # Wetter months rain more often; spread the monthly total over wet days.
        wet_chance = min(0.85, monthly_rain / 300)
        rainy = rng.random() < wet_chance
        rainfall = (monthly_rain / max(1.0, 30 * wet_chance)) * rng.uniform(0.4, 2.0) if rainy else 0.0
        probability = rng.uniform(0.6, 0.9) if rainy else rng.uniform(0.0, max(0.05, wet_chance / 2))
        condition = ("Heavy rain" if rainfall >= 35 else "Rain" if rainfall >= 2.5
                     else "Light rain" if rainfall > 0 else "Cloudy" if wet_chance > 0.3 else "Sunny")

        return DailyForecast(
            date=day.isoformat(),
            temp_min_c=round(profile["tmin_c"][month] + rng.uniform(-1.5, 1.5), 1),
            temp_max_c=round(profile["tmax_c"][month] + rng.uniform(-1.5, 1.5), 1),
            humidity_pct=max(10, min(100, round(profile["humidity_pct"][month] + rng.uniform(-6, 6)))),
            rainfall_mm=round(rainfall, 1),
            rain_probability=round(probability, 2),
            wind_kmh=round(rng.uniform(5, 22), 1),
            condition=condition,
        )
