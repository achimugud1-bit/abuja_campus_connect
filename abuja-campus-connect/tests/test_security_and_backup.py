import hashlib
import hmac
import io
import sqlite3

from PIL import Image

from backup import copy_state
from conftest import new_student


def test_cross_site_mutation_and_malformed_json(client, student):
    assert student.post("/api/logout", headers={"Origin": "https://example.invalid"}).status_code == 403
    assert student.get("/api/me").status_code == 200
    assert client.post("/api/login", json=["wrong schema"]).status_code == 400
    assert client.post("/api/login", json={"email": [], "password": {}}).status_code == 400


def test_cookie_and_password_change_revocation(app):
    student, email = new_student(app)
    other = app.test_client()
    response = other.post("/api/login", json={"email": email, "password": "password123"},
                          base_url="https://campus.example.invalid")
    cookie = response.headers["Set-Cookie"]
    assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=Lax"))
    assert student.post("/api/password/change", json={"current": "password123", "new": "updated-pass123"}).status_code == 200
    assert student.get("/api/me").status_code == 200
    assert other.get("/api/me", base_url="https://campus.example.invalid").status_code == 401


def test_avatar_reencodes_a_real_image_and_rejects_a_mislabeled_file(student, mod):
    invalid = student.post("/api/avatar", data={"avatar": (io.BytesIO(b"not an image"), "test.png")})
    assert invalid.status_code == 400
    data = io.BytesIO()
    Image.new("RGB", (8, 8), "navy").save(data, "PNG")
    data.write(b"trailing metadata")
    data.seek(0)
    valid = student.post("/api/avatar", data={"avatar": (data, "test.png")})
    assert valid.status_code == 200
    image = student.get("/static/uploads/" + valid.json["avatar"])
    assert image.status_code == 200
    assert b"trailing metadata" not in image.data


def test_signed_webhook_rejects_malformed_structure(client, mod, monkeypatch):
    secret = "mock-webhook-fixture"
    monkeypatch.setattr(mod, "PAYSTACK_SECRET_KEY", secret)
    body = b'{"event":"charge.success","data":[]}'
    signature = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    result = client.post("/api/payments/webhook", data=body,
                         headers={"X-Paystack-Signature": signature, "Content-Type": "application/json"})
    assert result.status_code == 400


def test_restore_database_and_files_under_fresh_path(app, mod, tmp_path, monkeypatch):
    client, email = new_student(app)
    source = tmp_path / "source"
    copy_state(mod.DATA_DIR, source, "test.db")
    (source / "attachments" / "example.txt").write_text("isolated attachment")
    snapshot = tmp_path / "snapshot"
    restored = tmp_path / "restored"
    copy_state(source, snapshot, "test.db")
    copy_state(snapshot, restored, "test.db")
    with sqlite3.connect(restored / "test.db") as conn:
        assert conn.execute("SELECT email FROM users WHERE email=?", (email,)).fetchone() == (email,)
    assert (restored / "attachments" / "example.txt").read_text() == "isolated attachment"
    monkeypatch.setattr(mod, "DB_PATH", str(restored / "test.db"))
    assert client.get("/api/me").status_code == 200


def test_simultaneous_checkout_reserves_only_one_last_seat(app, student):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from test_tickets import make_event

    event = make_event(student, price=500, capacity=1)
    buyers = [new_student(app)[0] for _ in range(2)]
    barrier = Barrier(2)

    def checkout(buyer):
        barrier.wait(timeout=5)
        return buyer.post(f"/api/events/{event}/checkout", json={}).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(checkout, buyers)) == [200, 409]


def test_bad_provider_checkout_response_releases_seat(app, student, mod, monkeypatch):
    from test_tickets import make_event

    event = make_event(student, price=500, capacity=1)
    buyer, _ = new_student(app)
    next_buyer, _ = new_student(app)
    monkeypatch.setattr(mod, "PAYSTACK_SECRET_KEY", "provider-test-fixture")
    monkeypatch.setattr(mod, "paystack_request", lambda *args: {"status": True, "data": {}})
    assert buyer.post(f"/api/events/{event}/checkout", json={}).status_code == 502
    monkeypatch.setattr(mod, "PAYSTACK_SECRET_KEY", "")
    assert next_buyer.post(f"/api/events/{event}/checkout", json={}).status_code == 200
