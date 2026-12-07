import pytest

from app.services.models import FieldInput
from app.services.recommendation import (UNLISTED_SOIL_CAP, WEIGHTS, RecommendationEngine,
                                         trapezoid_fit)


@pytest.fixture
def engine(reference):
    return RecommendationEngine(reference)


def crop(reference, crop_id):
    return next(c for c in reference.crops if c["id"] == crop_id)


def points(result):
    return {part["factor"]: part["points"] for part in result["breakdown"]}


def test_weights_total_100():
    assert sum(WEIGHTS.values()) == 100


@pytest.mark.parametrize("value, expected", [
    (20, 1.0), (30, 1.0),      # optimal band, inclusive
    (10, 0.4), (40, 0.4),      # hard limits
    (15, 0.7), (35, 0.7),      # halfway between limit and optimum
    (8, 0.2), (42, 0.2),       # halfway into the margin
    (6, 0.0), (44, 0.0), (-50, 0.0), (90, 0.0),
])
def test_trapezoid_shape(value, expected):
    assert trapezoid_fit(value, [10, 20, 30, 40], 4, 4) == pytest.approx(expected)


def test_ideal_conditions_score_full_marks(engine, reference):
    field = FieldInput("x", "black", "kharif", 800)
    result = engine.score_crop(crop(reference, "cotton"), field, 27)
    assert result["score"] == 100
    assert result["rating"] == "Highly suitable"
    assert result["excluded_reason"] is None


def test_wrong_season_is_excluded(engine, reference):
    field = FieldInput("x", "loamy", "kharif", 500)
    result = engine.score_crop(crop(reference, "wheat"), field, 18)
    assert "Kharif" in result["excluded_reason"]
    assert result["rating"] is None


def test_lethal_temperature_excludes_despite_other_fits(engine, reference):
    field = FieldInput("x", "alluvial", "rabi", 500)
    result = engine.score_crop(crop(reference, "wheat"), field, 40)
    assert "warmer" in result["excluded_reason"]


def test_unlisted_soil_is_capped(engine, reference):
    field = FieldInput("x", "sandy", "kharif", 800)  # cotton does not list sandy soil
    result = engine.score_crop(crop(reference, "cotton"), field, 27)
    assert result["score"] == UNLISTED_SOIL_CAP
    assert result["score_capped"] is True
    assert result["rating"] == "Marginal"


def test_irrigation_fills_shortfall(engine, reference):
    wheat = crop(reference, "wheat")  # optimum starts at 400 mm
    scores = {
        level: points(engine.score_crop(wheat, FieldInput("x", "loamy", "rabi", 80, None, level), 18))["water"]
        for level in ("none", "limited", "full")
    }
    assert scores["none"] == 0
    assert 0 < scores["limited"] < scores["full"] == WEIGHTS["water"]


@pytest.mark.parametrize("level", ["limited", "full"])
def test_irrigation_does_not_worsen_excess_rain(engine, reference, level):
    wheat = crop(reference, "wheat")
    dry = engine.score_crop(wheat, FieldInput("x", "loamy", "rabi", 900, None, "none"), 18)
    wet = engine.score_crop(wheat, FieldInput("x", "loamy", "rabi", 900, None, level), 18)
    assert points(dry)["water"] == points(wet)["water"]


def test_recommend_ranks_limits_and_accounts_for_every_crop(engine, reference):
    result = engine.recommend(FieldInput("x", "black", "kharif", 700, None, "limited"), 26, top_n=3)
    scores = [item["score"] for item in result["recommendations"]]
    assert len(scores) == 3
    assert scores == sorted(scores, reverse=True)
    assert result["suitable_count"] + len(result["excluded"]) == len(reference.crops)


def test_no_suitable_crop(engine):
    result = engine.recommend(FieldInput("x", "sandy", "rabi", 0), 50)
    assert result["recommendations"] == []
    assert result["suitable_count"] == 0


def test_breakdown_adds_up_to_score(engine, reference):
    field = FieldInput("x", "red", "zaid", 300, None, "limited")
    for item in reference.crops:
        result = engine.score_crop(item, field, 31)
        if not result["score_capped"]:
            assert sum(points(result).values()) == pytest.approx(result["score"])
