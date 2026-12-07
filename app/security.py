"""CSRF protection for HTML forms and conservative response headers.

The JSON API is exempt from CSRF tokens: it only accepts `application/json`
bodies, and browsers cannot send those cross-site without a CORS preflight,
which this app never approves.
"""
from __future__ import annotations

import hmac
import secrets

from flask import Flask, abort, current_app, request, session


def csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def register_security(app: Flask) -> None:
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def verify_csrf() -> None:
        if not current_app.config.get("CSRF_ENABLED"):
            return
        if request.method != "POST" or request.blueprint != "web":
            return
        sent = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not expected or not hmac.compare_digest(sent.encode(), expected.encode()):
            abort(400, description="Your form session expired. Reload the page and try again.")

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
        )
        return response
