"""Input validation shared by the HTML forms and the JSON API."""
from __future__ import annotations

import math
import unicodedata

from .errors import ValidationError
from .services.models import FieldInput
from .services.reference_data import ReferenceData

RAINFALL_RANGE = (0.0, 5000.0)      # mm over the growing season
TEMPERATURE_RANGE = (-10.0, 55.0)   # mean degrees Celsius
TOP_N_RANGE = (1, 10)
FORECAST_DAYS_RANGE = (1, 5)
DEFAULT_TOP_N = 5

RECOMMENDATION_FIELDS = {
    "location", "soil_type", "season", "rainfall_mm",
    "temperature_c", "irrigation", "top_n", "save",
}


def clean_location(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Location is required.")
    text = " ".join(value.split())
    if not 2 <= len(text) <= 80:
        raise ValueError("Location must be 2 to 80 characters.")
    # Letters in any script (including combining vowel signs), digits and
    # the punctuation that appears in place names.
    for char in text:
        if unicodedata.category(char)[0] not in "LMN" and char not in " ,.'-()":
            raise ValueError("Location contains characters that are not allowed.")
    return text


def _number(value: object, label: str, low: float, high: float) -> float:
    # bool is a subclass of int, so reject it explicitly.
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{label} must be a number.")
    try:
        number = float(value)
    except (ValueError, OverflowError):
        raise ValueError(f"{label} must be a number.") from None
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{label} must be between {low:g} and {high:g}.")
    return number


def _whole(value: object, label: str, low: int, high: int) -> int:
    number = _number(value, label, low, high)
    if not number.is_integer():
        raise ValueError(f"{label} must be a whole number.")
    return int(number)


def _choice(value: object, label: str, allowed: dict) -> str:
    key = value.strip().lower() if isinstance(value, str) else ""
    if key not in allowed:
        raise ValueError(f"{label} must be one of: {', '.join(allowed)}.")
    return key


def parse_forecast_days(value: object) -> int:
    if value in (None, ""):
        return FORECAST_DAYS_RANGE[1]
    try:
        return _whole(value, "days", *FORECAST_DAYS_RANGE)
    except ValueError as exc:
        raise ValidationError(str(exc), {"days": str(exc)}) from None


def parse_location(value: object) -> str:
    try:
        return clean_location(value)
    except ValueError as exc:
        raise ValidationError(str(exc), {"location": str(exc)}) from None


def parse_recommendation_input(
    data: dict, reference: ReferenceData, *, strict: bool = False
) -> tuple[FieldInput, int]:
    """Validate raw input and return (FieldInput, top_n).

    All field errors are collected so the user can fix them in one pass.
    With strict=True (the API), unknown keys are rejected to catch typos.
    """
    errors: dict[str, str] = {}
    if strict:
        for key in sorted(set(data) - RECOMMENDATION_FIELDS):
            errors[key] = "Unknown field."

    def check(name, func):
        try:
            return func()
        except ValueError as exc:
            errors[name] = str(exc)
            return None

    def blank(name):
        return data.get(name) is None or str(data.get(name)).strip() == ""

    location = check("location", lambda: clean_location(data.get("location")))
    soil = check("soil_type", lambda: _choice(data.get("soil_type"), "Soil type", reference.soils))
    season = check("season", lambda: _choice(data.get("season"), "Season", reference.seasons))
    rainfall = check("rainfall_mm", lambda: _number(data.get("rainfall_mm"), "Rainfall", *RAINFALL_RANGE))
    temperature = None
    if not blank("temperature_c"):
        temperature = check("temperature_c", lambda: _number(
            data.get("temperature_c"), "Temperature", *TEMPERATURE_RANGE))
    irrigation = "none"
    if not blank("irrigation"):
        irrigation = check("irrigation", lambda: _choice(
            data.get("irrigation"), "Irrigation", reference.irrigation))
    top_n = DEFAULT_TOP_N
    if not blank("top_n"):
        top_n = check("top_n", lambda: _whole(data.get("top_n"), "top_n", *TOP_N_RANGE))

    if errors:
        raise ValidationError("Please correct the highlighted fields.", errors)

    return FieldInput(location, soil, season, rainfall, temperature, irrigation), top_n
