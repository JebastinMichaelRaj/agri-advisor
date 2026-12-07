"""Plain data objects passed between layers."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class FieldInput:
    """What the farmer tells us about a field."""

    location: str
    soil_type: str
    season: str
    rainfall_mm: float
    temperature_c: float | None = None
    irrigation: str = "none"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class DailyForecast:
    date: str                 # ISO date, local to the location
    temp_min_c: float
    temp_max_c: float
    humidity_pct: int
    rainfall_mm: float
    rain_probability: float   # 0 to 1
    wind_kmh: float
    condition: str


@dataclass(frozen=True)
class Forecast:
    location: str
    provider: str
    is_sample: bool           # True for generated demo data, never real weather
    days: tuple[DailyForecast, ...]

    def to_dict(self) -> dict:
        return {
            "location": self.location,
            "provider": self.provider,
            "is_sample": self.is_sample,
            "days": [asdict(day) for day in self.days],
        }
