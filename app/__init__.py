"""Application factory."""
from __future__ import annotations

from pathlib import Path

from flask import Flask

from .config import load_config
from .errors import register_error_handlers
from .logging_config import configure_logging
from .routes.api import api_bp
from .routes.web import web_bp
from .security import register_security
from .services.advisory import AdvisoryService
from .services.history import HistoryRepository
from .services.recommendation import RecommendationEngine
from .services.reference_data import load_reference_data
from .services.weather import build_weather_service


def create_app(overrides: dict | None = None) -> Flask:
    """Build a configured Flask app. `overrides` is mainly used by tests."""
    app = Flask(__name__, instance_path=str(Path(__file__).resolve().parent.parent / "instance"),
                instance_relative_config=True)
    app.config.update(load_config(app.instance_path))
    if overrides:
        app.config.update(overrides)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    configure_logging(app)

    # Services are built once and shared by the web and API routes.
    reference = load_reference_data()
    weather = build_weather_service(app.config, reference, clock=app.config.get("CLOCK"))
    history = HistoryRepository(app.config["HISTORY_DB_PATH"])
    app.extensions["reference"] = reference
    app.extensions["weather"] = weather
    app.extensions["history"] = history
    app.extensions["advisory"] = AdvisoryService(
        engine=RecommendationEngine(reference),
        weather=weather,
        history=history,
        reference=reference,
    )

    register_security(app)
    register_error_handlers(app)
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp, url_prefix="/api/v1")

    app.logger.info("Application ready (weather provider: %s)", weather.provider_name)
    return app
