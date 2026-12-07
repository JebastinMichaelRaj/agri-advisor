"""Orchestrates one advisory report: temperature, crops, weather, history."""
from __future__ import annotations

import logging

from ..errors import LocationNotFoundError, WeatherProviderError
from .history import HistoryRepository
from .models import FieldInput, Forecast
from .recommendation import RecommendationEngine
from .reference_data import ReferenceData
from .suggestions import build_suggestions
from .weather import WeatherService

logger = logging.getLogger(__name__)


class AdvisoryService:
    def __init__(self, engine: RecommendationEngine, weather: WeatherService,
                 history: HistoryRepository, reference: ReferenceData):
        self.engine = engine
        self.weather = weather
        self.history = history
        self.reference = reference

    def weather_advice(self, location: str, days: int = 5) -> dict:
        forecast = self.weather.get_forecast(location, days)
        return {**forecast.to_dict(), "suggestions": build_suggestions(forecast)}

    def _season_temperature(self, field: FieldInput, forecast: Forecast | None):
        """Pick the temperature used for scoring, and say where it came from.

        A few days of forecast say little about a season months away, so the
        forecast is used only for real data when that season is under way.
        """
        if field.temperature_c is not None:
            return field.temperature_c, "entered by you"

        season = self.reference.seasons[field.season]
        known = self.reference.find_location(field.location)
        if known:
            months = [m - 1 for m in season["months"]]
            mean = sum(known["tmin_c"][m] + known["tmax_c"][m] for m in months) / (2 * len(months))
            return round(mean, 1), f"typical {field.season} temperature for {known['name']} (sample climate table)"

        current = self.reference.season_for_month(self.weather.clock().month)
        if forecast and not forecast.is_sample and current == field.season:
            mean = sum(d.temp_min_c + d.temp_max_c for d in forecast.days) / (2 * len(forecast.days))
            return round(mean, 1), f"average of the {len(forecast.days)}-day live forecast"

        return float(season["default_temp_c"]), f"generic {field.season} default (enter a value for better results)"

    def create_report(self, field: FieldInput, top_n: int = 5, save: bool = True) -> dict:
        forecast, weather_block, weather_error = None, None, None
        try:
            forecast = self.weather.get_forecast(field.location)
            weather_block = {**forecast.to_dict(), "suggestions": build_suggestions(forecast)}
        except (WeatherProviderError, LocationNotFoundError) as exc:
            # Crop scoring does not depend on the weather service being up.
            logger.warning("Report built without weather: %s", exc.message)
            weather_error = exc.message

        temperature, source = self._season_temperature(field, forecast)
        result = self.engine.recommend(field, temperature, top_n)
        report = {
            "input": field.to_dict(),
            "temperature_used_c": temperature,
            "temperature_source": source,
            **result,
            "weather": weather_block,
            "weather_error": weather_error,
        }
        report["id"] = self.history.add(report) if save else None
        return report
