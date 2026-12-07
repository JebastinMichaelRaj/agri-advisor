"""Application exceptions and the handlers that turn them into responses."""
from __future__ import annotations

import logging

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for expected errors that are safe to show to users."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class LocationNotFoundError(AppError):
    status_code = 404
    code = "location_not_found"


class WeatherProviderError(AppError):
    status_code = 502
    code = "weather_unavailable"


def _respond(status: int, code: str, message: str, details: dict | None = None):
    """JSON for API paths, an HTML error page for everything else."""
    if request.path.startswith("/api/"):
        body = {"error": {"code": code, "message": message, "details": details or {}}}
        return jsonify(body), status
    return render_template("error.html", status=status, message=message), status


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(AppError)
    def handle_app_error(error: AppError):
        logger.warning("%s: %s %s", error.code, error.message, error.details or "")
        return _respond(error.status_code, error.code, error.message, error.details)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        code = error.name.lower().replace(" ", "_")
        return _respond(error.code or 500, code, error.description or error.name)

    @app.errorhandler(Exception)
    def handle_unexpected(error: Exception):
        logger.exception("Unhandled error")
        return _respond(500, "internal_error", "Something went wrong on our side.")
