"""Accounts, sessions and brute-force protection."""
import subprocess
import sys

from conftest import DEMO, new_student


def test_register_then_me(app):
    c, email = new_student(app, name="Amina Bello")
    me = c.get("/api/me").get_json()
    assert me["ok"] and me["user"]["email"] == email


def test_register_validation(client):
    bad = [
        {"name": "A", "email": "a@b.ng", "university": "Baze University", "password": "password123"},
        {"name": "Ade Obi", "email": "not-an-email", "university": "Baze University", "password": "password123"},
        {"name": "Ade Obi", "email": "ade@b.ng", "university": "Baze University", "password": "short"},
        {},
    ]
    for payload in bad:
        assert client.post("/api/register", json=payload).status_code == 400


def test_duplicate_email_rejected(client):
    r = client.post("/api/register", json={"name": "Copy Cat", "email": DEMO["email"], "university": "Baze University", "password": "password123"})
    assert r.status_code in (400, 409)


def test_wrong_password(client):
    r = client.post("/api/login", json={"email": DEMO["email"], "password": "nope-nope"})
    assert r.status_code == 401
    assert client.get("/api/me").status_code == 401


def test_passwords_are_hashed(mod):
    conn = mod.get_db()
    row = conn.execute("SELECT password_hash FROM users WHERE email=?", (DEMO["email"],)).fetchone()
    conn.close()
    assert row["password_hash"] != DEMO["password"]
    assert row["password_hash"].startswith(("scrypt:", "pbkdf2:"))


def test_logout_ends_session(demo):
    assert demo.get("/api/me").status_code == 200
    demo.post("/api/logout")
    assert demo.get("/api/me").status_code == 401


def test_login_rate_limit_blocks_after_repeated_failures(client, mod):
    for _ in range(mod.LOGIN_MAX_FAILS):
        assert client.post("/api/login", json={"email": DEMO["email"], "password": "wrong-password"}).status_code == 401
    # even the correct password is refused while blocked
    r = client.post("/api/login", json=DEMO)
    assert r.status_code == 429
    assert "Too many" in r.get_json()["error"]


def test_own_login_does_not_reset_victim_counter(app, mod):
    attacker, email = new_student(app)
    attacker.post("/api/logout")
    for _ in range(mod.LOGIN_MAX_FAILS - 1):
        attacker.post("/api/login", json={"email": DEMO["email"], "password": "guess"})
    # attacker signs into their own account from the same IP...
    assert attacker.post("/api/login", json={"email": email, "password": "password123"}).status_code == 200
    attacker.post("/api/logout")
    # ...but the victim's failures still count
    attacker.post("/api/login", json={"email": DEMO["email"], "password": "guess"})
    assert attacker.post("/api/login", json=DEMO).status_code == 429


def test_protected_api_requires_login(client):
    assert client.post("/api/events", json={"title": "x"}).status_code == 401
    assert client.get("/api/tickets/mine").status_code == 401


def test_new_account_can_sign_back_in_and_navigate(app):
    client, email = new_student(app)
    for path in ("/dashboard", "/messages", "/settings"):
        assert client.get(path).status_code == 200
    assert client.post("/api/logout").status_code == 200
    assert client.get("/messages").status_code == 302
    assert client.post("/api/login", json={"email": email, "password": "password123"}).status_code == 200
    for path in ("/dashboard", "/messages", "/settings", "/api/me"):
        assert client.get(path).status_code == 200


def test_registration_session_survives_worker_restart(app):
    client, _ = new_student(app)
    cookie = client.get_cookie(app.config["SESSION_COOKIE_NAME"])
    subprocess.run(
        [sys.executable, "-c", """
import sys
from app import app
client = app.test_client()
client.set_cookie(app.config["SESSION_COOKIE_NAME"], sys.stdin.read())
for path in ("/dashboard", "/messages", "/settings", "/api/me"):
    assert client.get(path).status_code == 200, path
"""],
        input=cookie.value,
        text=True,
        check=True,
        timeout=15,
    )
