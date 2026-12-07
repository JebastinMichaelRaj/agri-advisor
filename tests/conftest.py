from datetime import date

import pytest

from app import create_app
from app.services.reference_data import load_reference_data

TODAY = date(2026, 7, 15)


@pytest.fixture(scope="session")
def reference():
    return load_reference_data()


@pytest.fixture
def app(tmp_path):
    # Every value that could come from a developer's .env is pinned here.
    return create_app({
        "TESTING": True,
        "WEATHER_PROVIDER": "mock",
        "OPENWEATHER_API_KEY": "",
        "HISTORY_DB_PATH": str(tmp_path / "history.db"),
        "CLOCK": lambda: TODAY,
        "LOG_TO_FILE": False,
        "CSRF_ENABLED": False,
    })


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def payload():
    return {"location": "Pune", "soil_type": "black", "season": "kharif",
            "rainfall_mm": 700, "irrigation": "limited"}
