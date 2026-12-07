"""Pluggable weather providers. See base.WeatherProvider to add your own."""
from .service import WeatherService, build_weather_service

__all__ = ["WeatherService", "build_weather_service"]
