"""Rule-based field suggestions derived from a short-range forecast.

Every suggestion states the `trigger` (the data that fired the rule).
Severity: 'warning' (act now) > 'watch' (be prepared) > 'info'.
"""
from __future__ import annotations

from .models import Forecast

HEAVY_RAIN_DAY_MM = 50
HEAVY_RAIN_TOTAL_MM = 100
RAIN_SOON_MM = 10
RAIN_SOON_PROBABILITY = 0.7
DRY_TOTAL_MM = 5
DRY_MIN_TMAX_C = 30
HEAT_TMAX_C = 38
FROST_TMIN_C = 4
COLD_TMIN_C = 10
HUMID_PCT = 80
HUMID_TEMP_RANGE_C = (18, 32)
WINDY_KMH = 30
SEVERITY_ORDER = {"warning": 0, "watch": 1, "info": 2}


def _item(severity, category, title, message, trigger):
    return {"severity": severity, "category": category, "title": title,
            "message": message, "trigger": trigger}


def build_suggestions(forecast: Forecast) -> list[dict]:
    days = forecast.days
    if not days:
        return []
    out = []
    span = f"{len(days)}-day"
    total_rain = sum(d.rainfall_mm for d in days)
    wettest = max(d.rainfall_mm for d in days)
    hottest = max(d.temp_max_c for d in days)
    coldest = min(d.temp_min_c for d in days)
    humidity = sum(d.humidity_pct for d in days) / len(days)
    mean_temp = sum(d.temp_min_c + d.temp_max_c for d in days) / (2 * len(days))
    windiest = max(d.wind_kmh for d in days)
    soon = days[:2]
    soon_rain = sum(d.rainfall_mm for d in soon)
    soon_probability = max(d.rain_probability for d in soon)

    heavy = wettest >= HEAVY_RAIN_DAY_MM or total_rain >= HEAVY_RAIN_TOTAL_MM
    if heavy:
        out.append(_item("warning", "drainage", "Heavy rain expected",
                         "Clear field drains, hold back irrigation and fertiliser, and protect harvested produce.",
                         f"{total_rain:.0f} mm over the {span} outlook; wettest day {wettest:.0f} mm"))
    if soon_rain >= RAIN_SOON_MM or soon_probability >= RAIN_SOON_PROBABILITY:
        out.append(_item("watch", "spraying", "Delay spraying and top-dressing",
                         "Rain in the next two days could wash off sprays and leach fertiliser.",
                         f"next 2 days: {soon_rain:.0f} mm, up to {soon_probability:.0%} chance of rain"))
    if total_rain < DRY_TOTAL_MM and hottest >= DRY_MIN_TMAX_C:
        out.append(_item("watch", "irrigation", "Dry spell: plan irrigation",
                         "Check soil moisture and irrigate crops at sensitive stages. Mulch to reduce evaporation.",
                         f"{total_rain:.1f} mm over the {span} outlook with highs to {hottest:.0f} °C"))
    if hottest >= HEAT_TMAX_C:
        out.append(_item("warning", "heat", "Heat stress risk",
                         "Irrigate in the early morning or evening, shade nurseries and avoid transplanting at midday.",
                         f"maximum temperature {hottest:.1f} °C"))
    if coldest <= FROST_TMIN_C:
        out.append(_item("warning", "cold", "Frost risk",
                         "Give light irrigation in the evening and cover nurseries and tender vegetables.",
                         f"minimum temperature {coldest:.1f} °C"))
    elif coldest <= COLD_TMIN_C:
        out.append(_item("watch", "cold", "Cool nights",
                         "Germination and growth of warm-season crops may slow; delay their sowing.",
                         f"minimum temperature {coldest:.1f} °C"))
    low, high = HUMID_TEMP_RANGE_C
    if humidity >= HUMID_PCT and low <= mean_temp <= high:
        out.append(_item("watch", "disease", "Fungal disease pressure",
                         "Scout leaves often, improve air flow and use locally recommended protection if symptoms appear.",
                         f"average humidity {humidity:.0f}% at {mean_temp:.0f} °C"))
    if windiest >= WINDY_KMH:
        out.append(_item("watch", "wind", "Strong winds",
                         "Avoid spraying and support tall or staked crops.",
                         f"wind up to {windiest:.0f} km/h"))
    if not out:
        out.append(_item("info", "general", "Conditions look favourable",
                         "No weather risks detected. Continue routine field operations.",
                         f"no thresholds exceeded in the {span} outlook"))
    out.sort(key=lambda s: SEVERITY_ORDER[s["severity"]])
    return out
