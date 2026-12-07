"""Server-rendered pages."""
from __future__ import annotations

import math
from datetime import date, datetime

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for

from ..errors import LocationNotFoundError, ValidationError, WeatherProviderError
from ..services import recommendation, suggestions
from ..validation import parse_location, parse_recommendation_input

web_bp = Blueprint("web", __name__)
PER_PAGE = 10


def _service(name: str):
    return current_app.extensions[name]


@web_bp.app_template_filter("day_label")
def day_label(value: str) -> str:
    return date.fromisoformat(value).strftime("%a %d %b")


@web_bp.app_template_filter("timestamp")
def timestamp(value: str) -> str:
    return datetime.fromisoformat(value).strftime("%d %b %Y, %H:%M UTC")


@web_bp.app_context_processor
def template_context():
    return {"reference": _service("reference"),
            "weather_provider": _service("weather").provider_name}


def _dashboard(values: dict, errors: dict, status: int = 200):
    recent, total = _service("history").list(1, 5)
    return render_template("dashboard.html", values=values, errors=errors,
                           recent=recent, total=total), status


@web_bp.get("/")
def dashboard():
    # Default the season to the one under way today.
    season = _service("reference").season_for_month(_service("weather").clock().month)
    return _dashboard({"season": season, "irrigation": "none", "top_n": "5"}, {})


@web_bp.post("/recommend")
def recommend():
    values = request.form.to_dict()
    try:
        field, top_n = parse_recommendation_input(values, _service("reference"))
    except ValidationError as exc:
        return _dashboard(values, exc.details, 422)
    report = _service("advisory").create_report(field, top_n=top_n, save=True)
    # Redirect so refreshing the result does not resubmit the form.
    return redirect(url_for("web.result", record_id=report["id"]), code=303)


@web_bp.get("/history/<int:record_id>")
def result(record_id: int):
    report = _service("history").get(record_id)
    if report is None:
        abort(404, description="That saved recommendation does not exist.")
    return render_template("result.html", report=report)


@web_bp.get("/weather")
def weather():
    location = request.args.get("location", "")
    advice, error, status = None, None, 200
    if location:
        try:
            location = parse_location(location)
            advice = _service("advisory").weather_advice(location)
        except (ValidationError, LocationNotFoundError, WeatherProviderError) as exc:
            error, status = exc.message, exc.status_code
    return render_template("weather.html", location=location, advice=advice, error=error), status


@web_bp.get("/history")
def history():
    page = max(1, min(request.args.get("page", 1, type=int), 1_000_000))
    items, total = _service("history").list(page, PER_PAGE)
    pages = max(1, math.ceil(total / PER_PAGE))
    if page > pages:
        return redirect(url_for("web.history", page=pages))
    return render_template("history.html", items=items, total=total, page=page, pages=pages)


@web_bp.post("/history/<int:record_id>/delete")
def delete_record(record_id: int):
    if _service("history").delete(record_id):
        flash("Recommendation deleted.")
    else:
        flash("That recommendation no longer exists.")
    return redirect(url_for("web.history"), code=303)


@web_bp.post("/history/clear")
def clear_history():
    count = _service("history").clear()
    flash(f"Cleared {count} saved recommendation(s).")
    return redirect(url_for("web.history"), code=303)


@web_bp.get("/how-it-works")
def how_it_works():
    return render_template("how_it_works.html", rules=recommendation, thresholds=suggestions)
