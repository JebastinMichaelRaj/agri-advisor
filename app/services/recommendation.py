"""Transparent, additive crop-suitability scoring.

Each crop is scored out of 100:

    soil         30   preferred 100%, tolerated 60%, otherwise 0%
    season       25   main season 100%, possible season 60%, otherwise excluded
    water        25   trapezoid over [min, opt_low, opt_high, max]
    temperature  20   trapezoid over [min, opt_low, opt_high, max]

Hard rules (a good score elsewhere cannot make up for these):
    * wrong season, or zero water / temperature fit  -> crop is excluded
    * unlisted soil                                  -> score capped at 55
    * total below 50                                 -> crop is excluded
"""
from __future__ import annotations

from .models import FieldInput
from .reference_data import ReferenceData

WEIGHTS = {"soil": 30, "season": 25, "water": 25, "temperature": 20}
PARTIAL_FIT = 0.6                # tolerated soil / secondary season
EDGE_FIT = 0.4                   # fit exactly at a crop's min or max
TEMP_MARGIN_C = 4.0              # fit fades to zero this far beyond min/max
WATER_MARGIN_FRACTION = 0.3      # same idea, as a fraction of the limit
UNLISTED_SOIL_CAP = 55
MINIMUM_SCORE = 50
RATINGS = ((80, "Highly suitable"), (65, "Suitable"), (MINIMUM_SCORE, "Marginal"))


def trapezoid_fit(value: float, limits: list, low_margin: float, high_margin: float) -> float:
    """Fit between 0 and 1.

        1.0            inside [opt_low, opt_high]
        1.0 -> 0.4     moving from the optimal band out to min or max
        0.4 -> 0.0     moving a further `margin` beyond min or max
    """
    low, opt_low, opt_high, high = limits
    if opt_low <= value <= opt_high:
        return 1.0
    if value < opt_low:
        edge, optimum, margin, beyond = low, opt_low, low_margin, low - value
    else:
        edge, optimum, margin, beyond = high, opt_high, high_margin, value - high
    if beyond <= 0:  # between the optimal band and the hard limit
        span = abs(optimum - edge)
        distance = abs(value - edge)
        return EDGE_FIT + (1 - EDGE_FIT) * (distance / span if span else 1.0)
    if margin <= 0 or beyond >= margin:
        return 0.0
    return EDGE_FIT * (1 - beyond / margin)


class RecommendationEngine:
    def __init__(self, reference: ReferenceData):
        self.reference = reference

    # -- individual factors: each returns (fit 0..1, explanation) -----------
    def _soil(self, crop: dict, soil: str):
        label = self.reference.soils[soil]["label"]
        if soil in crop["soils_preferred"]:
            return 1.0, f"{label} soil is preferred for this crop."
        if soil in crop["soils_tolerated"]:
            return PARTIAL_FIT, f"{label} soil is workable but not ideal."
        return 0.0, f"{label} soil is not listed as suitable."

    def _season(self, crop: dict, season: str):
        name = season.capitalize()
        if season in crop["seasons_primary"]:
            return 1.0, f"{name} is a main growing season."
        if season in crop["seasons_secondary"]:
            return PARTIAL_FIT, f"Can be grown in {name}, though it is not the main season."
        return 0.0, f"Not normally grown in {name}."

    def _water(self, crop: dict, rainfall: float, irrigation: str):
        low, opt_low, opt_high, high = crop["water_mm"]
        supplement = self.reference.irrigation[irrigation]["supplement_mm"]
        # Irrigation can only fill a shortfall up to the optimum; it never
        # adds to excess rain. None means "as much as the crop needs".
        if supplement is None:
            added = max(0.0, opt_low - rainfall)
        else:
            added = max(0.0, min(supplement, opt_low - rainfall))
        water = rainfall + added
        fit = trapezoid_fit(water, crop["water_mm"],
                            low * WATER_MARGIN_FRACTION, high * WATER_MARGIN_FRACTION)
        supply = f"{water:.0f} mm available"
        if added:
            supply += f" ({rainfall:.0f} mm rain + {added:.0f} mm irrigation)"
        ideal = f"ideal {opt_low}-{opt_high} mm"
        if fit == 1.0:
            return fit, f"{supply}, within the {ideal} range."
        direction = "short of" if water < opt_low else "above"
        return fit, f"{supply}, {direction} the {ideal} range."

    def _temperature(self, crop: dict, temp: float):
        _, opt_low, opt_high, _ = crop["temp_c"]
        fit = trapezoid_fit(temp, crop["temp_c"], TEMP_MARGIN_C, TEMP_MARGIN_C)
        ideal = f"ideal {opt_low}-{opt_high} °C"
        if fit == 1.0:
            return fit, f"{temp:.1f} °C is within the {ideal} range."
        direction = "cooler" if temp < opt_low else "warmer"
        return fit, f"{temp:.1f} °C is {direction} than the {ideal} range."

    # -- whole crop ----------------------------------------------------------
    def score_crop(self, crop: dict, field: FieldInput, temperature_c: float) -> dict:
        results = {
            "soil": self._soil(crop, field.soil_type),
            "season": self._season(crop, field.season),
            "water": self._water(crop, field.rainfall_mm, field.irrigation),
            "temperature": self._temperature(crop, temperature_c),
        }
        breakdown = [
            {
                "factor": name,
                "points": round(WEIGHTS[name] * fit, 1),
                "max_points": WEIGHTS[name],
                "reason": reason,
            }
            for name, (fit, reason) in results.items()
        ]
        score = round(sum(item["points"] for item in breakdown), 1)
        capped = results["soil"][0] == 0 and score > UNLISTED_SOIL_CAP
        if capped:
            score = float(UNLISTED_SOIL_CAP)

        blocker = next(
            (results[name][1] for name in ("season", "water", "temperature") if results[name][0] == 0),
            None,
        )
        if blocker is None and score < MINIMUM_SCORE:
            blocker = f"Overall score {score:g} is below the minimum of {MINIMUM_SCORE}."

        return {
            "crop_id": crop["id"],
            "name": crop["name"],
            "category": crop["category"],
            "score": score,
            "rating": None if blocker else next(label for floor, label in RATINGS if score >= floor),
            "score_capped": capped,
            "breakdown": breakdown,
            "duration_days": crop["duration_days"],
            "tip": crop["tip"],
            "excluded_reason": blocker,
        }

    def recommend(self, field: FieldInput, temperature_c: float, top_n: int = 5) -> dict:
        scored = [self.score_crop(c, field, temperature_c) for c in self.reference.crops]
        # Highest score first; name breaks ties so results are deterministic.
        scored.sort(key=lambda item: (-item["score"], item["name"]))
        suitable = [item for item in scored if item["excluded_reason"] is None]
        excluded = [
            {"crop_id": i["crop_id"], "name": i["name"], "reason": i["excluded_reason"]}
            for i in scored if i["excluded_reason"] is not None
        ]
        return {
            "recommendations": suitable[:top_n],
            "suitable_count": len(suitable),
            "excluded": excluded,
        }
