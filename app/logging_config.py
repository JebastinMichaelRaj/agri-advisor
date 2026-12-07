"""Console and rotating-file logging, plus one access-log line per request."""
from __future__ import annotations

import logging
import time
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, g, request

FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"


def configure_logging(app: Flask) -> None:
    root = logging.getLogger("app")  # parent of every logger in this package
    root.setLevel(app.config["LOG_LEVEL"])
    # The factory can run many times (tests), so replace handlers, don't stack.
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(FORMAT)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    root.addHandler(console)

    if app.config.get("LOG_TO_FILE"):
        log_dir = Path(app.instance_path) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    @app.before_request
    def start_timer() -> None:
        g.request_id = uuid.uuid4().hex[:8]
        g.started = time.perf_counter()

    @app.after_request
    def log_request(response):
        elapsed = (time.perf_counter() - g.get("started", time.perf_counter())) * 1000
        # Only the path is logged: query strings may contain a user's location.
        root.info("%s %s %s -> %s (%.1f ms)", g.get("request_id", "-"),
                  request.method, request.path, response.status_code, elapsed)
        response.headers["X-Request-ID"] = g.get("request_id", "-")
        return response
