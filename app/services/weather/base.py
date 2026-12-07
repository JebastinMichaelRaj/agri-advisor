"""The interface every weather provider implements."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import Forecast


class WeatherProvider(ABC):
    name: str = "base"

    @abstractmethod
    def get_forecast(self, location: str, days: int) -> Forecast:
        """Return up to `days` daily forecasts, starting today.

        Raise LocationNotFoundError or WeatherProviderError on failure.
        """
