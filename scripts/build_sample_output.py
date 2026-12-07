"""Render samples/sample_result.html and samples/sample_api_response.json.

The page comes from the real templates and services with a fixed date and the
sample weather provider, so it matches what the app shows. The CSS is inlined
so the file opens directly in a browser.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from flask import render_template  # noqa: E402

from app import create_app  # noqa: E402
from app.services.models import FieldInput  # noqa: E402

SAMPLE_DATE = date(2026, 7, 15)
SAMPLE_FIELD = FieldInput("Pune", "black", "kharif", 700, None, "limited")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app({
            "WEATHER_PROVIDER": "mock",
            "HISTORY_DB_PATH": str(Path(tmp) / "sample.db"),
            "CLOCK": lambda: SAMPLE_DATE,
            "LOG_TO_FILE": False,
            "LOG_LEVEL": "WARNING",
        })
        report = app.extensions["advisory"].create_report(SAMPLE_FIELD, top_n=5, save=False)
        with app.test_request_context("/history/1"):
            html = render_template("result.html", report=report)

    css = (ROOT / "app/static/css/style.css").read_text(encoding="utf-8")
    html = re.sub(r'<link rel="stylesheet"[^>]*>', lambda _: f"<style>\n{css}</style>", html)
    html = re.sub(r"<script[^>]*></script>", "", html)
    # Navigation needs a running server, so make the links inert.
    html = re.sub(r'href="/[^"]*"', 'href="#"', html)
    banner = ('<p class="notice">Static sample of a result page: Pune, black soil, kharif, 700 mm '
              f'rain, limited irrigation, dated {SAMPLE_DATE:%d %B %Y}. Links are disabled.</p>')
    html = html.replace('<main id="main" class="wrap">', f'<main id="main" class="wrap">\n{banner}')

    out = ROOT / "samples"
    out.mkdir(exist_ok=True)
    (out / "sample_result.html").write_text(html, encoding="utf-8")
    (out / "sample_api_response.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Wrote samples/sample_result.html and samples/sample_api_response.json")


if __name__ == "__main__":
    main()
