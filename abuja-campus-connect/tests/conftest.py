"""Shared pytest fixtures.

The app reads DATA_DIR / DB_PATH when it is imported, so we point them at a throw-away folder
*before* importing it. Every test session gets a brand-new database with the demo seed data.
"""
import os
import sys
import tempfile

import pytest

_DATA = tempfile.mkdtemp(prefix="acc-tests-")
os.environ["DATA_DIR"] = _DATA
os.environ["DB_PATH"] = os.path.join(_DATA, "test.db")
os.environ.pop("PAYSTACK_SECRET_KEY", None)        # tests run in demo-payments mode by default
os.environ.pop("AI_API_KEY", None)                 # AI assistant uses the offline engine
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as app_module  # noqa: E402

DEMO = {"email": "team@abujacampusconnect.ng", "password": "demo1234"}
ADMIN = {"email": "admin@abujacampusconnect.ng", "password": "admin1234"}


@pytest.fixture(scope="session")
def app():
    app_module.app.config.update(TESTING=True)
    return app_module.app


@pytest.fixture()
def mod():
    """The app module itself, for monkeypatching config like PAYSTACK_SECRET_KEY."""
    return app_module


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    conn = app_module.get_db()
    conn.execute("DELETE FROM login_attempts")
    conn.commit(); conn.close()
    yield


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, creds):
    r = client.post("/api/login", json=creds)
    assert r.status_code == 200, r.get_json()
    return client


_counter = {"n": 0}


def new_student(app, name="Test Student", university="Baze University"):
    """Register a fresh student and return a logged-in client + their email."""
    _counter["n"] += 1
    email = f"student{_counter['n']}_{os.getpid()}@example.ng"
    c = app.test_client()
    r = c.post("/api/register", json={"name": name, "email": email, "university": university, "password": "password123"})
    assert r.status_code == 200, r.get_json()
    return c, email


@pytest.fixture()
def demo(app):
    return login(app.test_client(), DEMO)


@pytest.fixture()
def admin(app):
    return login(app.test_client(), ADMIN)


@pytest.fixture()
def student(app):
    c, _ = new_student(app)
    return c
