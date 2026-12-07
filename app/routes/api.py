"""JSON REST API, mounted at /api/v1."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from ..errors import AppError, NotFoundError, ValidationError
from ..validation import parse_forecast_days, parse_location, parse_recommendation_input

api_bp = Blueprint("api", __name__)


def _service(name: str):
    return current_app.extensions[name]


def _positive_int(name: str, default: int, maximum: int) -> int:
    raw = request.args.get(name)
    if raw is None:
        return default
    if not (raw.isascii() and raw.isdigit() and len(raw) <= 7 and 1 <= int(raw) <= maximum):
        message = f"{name} must be a whole number from 1 to {maximum}."
        raise ValidationError(message, {name: message})
    return int(raw)


@api_bp.get("/health")
def health():
    return jsonify(status="ok", weather_provider=_service("weather").provider_name)


@api_bp.get("/options")
def options():
    ref = _service("reference")
    return jsonify(
        soils=ref.soils,
        seasons=ref.seasons,
        irrigation=ref.irrigation,
        sample_locations=sorted(item["name"] for item in ref.locations.values()),
    )


@api_bp.get("/crops")
def crops():
    return jsonify(crops=_service("reference").crops)


@api_bp.post("/recommendations")
def recommendations():
    if not request.is_json:
        error = AppError("Send a JSON body with Content-Type: application/json.")
        error.status_code, error.code = 415, "unsupported_media_type"
        raise error
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise AppError("The request body must be a valid JSON object.")
    save = data.get("save", True)
    if not isinstance(save, bool):
        raise ValidationError("save must be true or false.", {"save": "Must be a boolean."})

    field, top_n = parse_recommendation_input(data, _service("reference"), strict=True)
    report = _service("advisory").create_report(field, top_n=top_n, save=save)
    return jsonify(report), 201 if save else 200


@api_bp.get("/weather")
def weather():
    location = parse_location(request.args.get("location"))
    days = parse_forecast_days(request.args.get("days"))
    return jsonify(_service("advisory").weather_advice(location, days))


@api_bp.get("/history")
def history_list():
    page = _positive_int("page", 1, 1_000_000)
    per_page = _positive_int("per_page", 10, 50)
    items, total = _service("history").list(page, per_page)
    return jsonify(items=items, total=total, page=page, per_page=per_page)


@api_bp.get("/history/<int:record_id>")
def history_detail(record_id: int):
    report = _service("history").get(record_id)
    if report is None:
        raise NotFoundError("No saved recommendation with that id.")
    return jsonify(report)


@api_bp.delete("/history/<int:record_id>")
def history_delete(record_id: int):
    if not _service("history").delete(record_id):
        raise NotFoundError("No saved recommendation with that id.")
    return "", 204
