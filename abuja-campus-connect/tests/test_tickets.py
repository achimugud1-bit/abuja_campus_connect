"""Paid events, checkout (demo + Paystack), QR tickets, check-in and capacity."""
import hashlib
import hmac
import json
from datetime import date, timedelta

import pytest

from conftest import new_student

FUTURE = (date.today() + timedelta(days=30)).isoformat()


def make_event(client, price=1500, capacity=0, title="Abuja Product Meetup"):
    r = client.post("/api/events", json={
        "title": title, "starts_at": f"{FUTURE}T14:00", "location": "Jabi Lake Mall",
        "category": "Tech", "description": "Talks and networking for student builders.",
        "price": price, "capacity": capacity})
    assert r.status_code == 200, r.get_json()
    return r.get_json()["id"]


def event_json(client, eid):
    return next(e for e in client.get("/api/events").get_json()["events"] if e["id"] == eid)


def buy(client, eid):
    """Run the full demo checkout and return the ticket code."""
    r = client.post(f"/api/events/{eid}/checkout", json={})
    d = r.get_json()
    assert d["ok"], d
    ref = d["url"].rsplit("/", 1)[-1]
    assert client.get(f"/pay/demo/{ref}").status_code == 200
    p = client.post(f"/api/payments/demo/{ref}", json={"action": "pay"}).get_json()
    assert p["ok"], p
    return p["url"].split("/tickets/")[1].split("?")[0]


@pytest.mark.parametrize("price", [50, -5, 2_000_000, "abc"])
def test_price_validation(student, price):
    r = student.post("/api/events", json={"title": "Bad price", "starts_at": FUTURE, "location": "Wuse",
                                          "description": "x" * 20, "price": price})
    assert r.status_code == 400


def test_events_api_exposes_ticket_info(demo):
    ev = next(e for e in demo.get("/api/events").get_json()["events"] if e["price"])
    for key in ("price", "capacity", "tickets_sold", "my_ticket", "sold_out"):
        assert key in ev


def test_free_rsvp_blocked_on_paid_event(app, student):
    eid = make_event(student)
    buyer, _ = new_student(app)
    r = buyer.post(f"/api/events/{eid}/rsvp")
    assert r.status_code == 400 and "ticket" in r.get_json()["error"].lower()


def test_checkout_rules(app, student):
    eid = make_event(student, price=0)
    assert student.post(f"/api/events/{eid}/checkout", json={}).status_code == 400     # free event
    paid = make_event(student, price=1000)
    assert student.post(f"/api/events/{paid}/checkout", json={}).status_code == 400    # organiser


def test_full_purchase_flow(app, student):
    eid = make_event(student, price=2500, capacity=10)
    buyer, _ = new_student(app, name="Chidi Okafor")
    code = buy(buyer, eid)

    # buyer sees the ticket, it is in their list, and they're now attending
    page = buyer.get(f"/tickets/{code}?paid=1")
    assert page.status_code == 200 and b"Payment confirmed" in page.data
    mine = buyer.get("/api/tickets/mine").get_json()["tickets"]
    assert any(t["code"] == code and t["amount_label"] == "₦2,500" for t in mine)
    ev = event_json(buyer, eid)
    assert ev["my_ticket"] == code and ev["is_rsvp"] and ev["tickets_sold"] == 1

    # QR code renders as SVG
    qr = buyer.get(f"/tickets/{code}/qr.svg")
    assert qr.status_code == 200 and qr.mimetype == "image/svg+xml" and b"<svg" in qr.data

    # buying again just points to the existing ticket (no double charge)
    again = buyer.post(f"/api/events/{eid}/checkout", json={}).get_json()
    assert again.get("already") and code in again["url"]

    # organiser: notified, sees the sale, and can check the ticket in exactly once
    notes = student.get("/api/notifications").get_json()["notifications"]
    assert any(n["kind"] == "ticket" for n in notes)
    sales = student.get("/api/tickets/sales").get_json()
    sale = next(e for e in sales["events"] if e["id"] == eid)
    assert sale["sold"] == 1 and sale["revenue_label"] == "₦2,500"
    assert student.get(f"/tickets/{code}").status_code == 200
    assert buyer.post(f"/api/tickets/{code}/checkin").status_code == 403       # holder can't self check-in
    assert student.post(f"/api/tickets/{code}/checkin").status_code == 200
    assert student.post(f"/api/tickets/{code}/checkin").status_code == 409     # no reuse


def test_ticket_privacy(app, student):
    eid = make_event(student, price=1000)
    buyer, _ = new_student(app)
    code = buy(buyer, eid)
    stranger, _ = new_student(app)
    assert stranger.get(f"/tickets/{code}").status_code == 404
    assert stranger.get(f"/tickets/{code}/qr.svg").status_code == 404
    assert app.test_client().get(f"/tickets/{code}").status_code in (302, 303)   # signed-out → login


def test_admin_can_open_any_ticket(app, student, admin):
    eid = make_event(student, price=1000)
    buyer, _ = new_student(app)
    code = buy(buyer, eid)
    assert admin.get(f"/tickets/{code}").status_code == 200


def test_capacity_and_sold_out(app, student):
    eid = make_event(student, price=500, capacity=1)
    first, _ = new_student(app)
    buy(first, eid)
    second, _ = new_student(app)
    assert event_json(second, eid)["sold_out"] is True
    r = second.post(f"/api/events/{eid}/checkout", json={})
    assert r.status_code == 409


def test_pending_checkout_holds_seat_until_cancelled(app, student):
    eid = make_event(student, price=500, capacity=1)
    a, _ = new_student(app)
    ref = a.post(f"/api/events/{eid}/checkout", json={}).get_json()["url"].rsplit("/", 1)[-1]
    b, _ = new_student(app)
    assert b.post(f"/api/events/{eid}/checkout", json={}).status_code == 409       # seat is held
    a.post(f"/api/payments/demo/{ref}", json={"action": "cancel"})
    assert b.post(f"/api/events/{eid}/checkout", json={}).status_code == 200       # released


def test_cannot_pay_someone_elses_checkout(app, student):
    eid = make_event(student, price=500)
    a, _ = new_student(app)
    ref = a.post(f"/api/events/{eid}/checkout", json={}).get_json()["url"].rsplit("/", 1)[-1]
    thief, _ = new_student(app)
    assert thief.post(f"/api/payments/demo/{ref}", json={"action": "pay"}).status_code == 404
    assert thief.get(f"/pay/demo/{ref}").status_code == 404


def test_paid_event_cannot_be_deleted(app, student):
    eid = make_event(student, price=700)
    buyer, _ = new_student(app)
    buy(buyer, eid)
    r = student.delete(f"/api/events/{eid}")
    assert r.status_code in (400, 409)


def test_mark_paid_is_idempotent(app, student, mod):
    eid = make_event(student, price=900)
    buyer, _ = new_student(app)
    buyer.post(f"/api/events/{eid}/checkout", json={})
    conn = mod.get_db()
    t = conn.execute("SELECT * FROM tickets WHERE event_id=? AND status='pending'", (eid,)).fetchone()
    assert mod.mark_ticket_paid(conn, t) is True
    assert mod.mark_ticket_paid(conn, t) is False          # stale row, already fulfilled → no double notify
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM notifications WHERE kind='ticket' AND link='/tickets' AND user_id=?",
                     (event_json(student, eid)["user_id"],)).fetchone()[0]
    conn.close()
    assert n >= 1


# ---------------- live-mode (Paystack) paths, with the network mocked ----------------
def test_paystack_checkout_and_callback_verification(app, student, mod, monkeypatch):
    monkeypatch.setattr(mod, "PAYSTACK_SECRET_KEY", "sk_test_fake")
    calls = []

    def fake_paystack(method, path, payload=None):
        calls.append((method, path, payload))
        if path == "/transaction/initialize":
            return {"status": True, "data": {"authorization_url": "https://checkout.paystack.com/abc"}}
        ref = path.rsplit("/", 1)[-1]
        conn = mod.get_db()
        amount = conn.execute("SELECT amount FROM tickets WHERE reference=?", (ref,)).fetchone()["amount"]
        conn.close()
        return {"status": True, "data": {"status": "success", "amount": amount, "currency": "NGN"}}

    monkeypatch.setattr(mod, "paystack_request", fake_paystack)
    eid = make_event(student, price=3000)
    buyer, _ = new_student(app)
    d = buyer.post(f"/api/events/{eid}/checkout", json={}).get_json()
    assert d["mode"] == "paystack" and d["url"].startswith("https://checkout.paystack.com/")
    init = calls[0][2]
    assert init["amount"] == 300000 and init["currency"] == "NGN"            # kobo
    # demo endpoints are switched off in live mode
    assert buyer.post(f"/api/payments/demo/{init['reference']}", json={}).status_code == 403
    r = buyer.get(f"/payments/callback?reference={init['reference']}")
    assert r.status_code in (302, 303) and "/tickets/" in r.headers["Location"] and "paid=1" in r.headers["Location"]


def test_paystack_amount_mismatch_is_rejected(app, student, mod, monkeypatch):
    monkeypatch.setattr(mod, "PAYSTACK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setattr(mod, "paystack_request", lambda m, p, payload=None:
                        {"status": True, "data": {"authorization_url": "https://x"}} if "initialize" in p
                        else {"status": True, "data": {"status": "success", "amount": 100, "currency": "NGN"}})
    eid = make_event(student, price=3000)
    buyer, _ = new_student(app)
    buyer.post(f"/api/events/{eid}/checkout", json={})
    conn = mod.get_db()
    ref = conn.execute("SELECT reference FROM tickets WHERE event_id=?", (eid,)).fetchone()["reference"]
    conn.close()
    r = buyer.get(f"/payments/callback?reference={ref}")
    assert "/tickets?payment=" in r.headers["Location"]
    assert buyer.get("/api/tickets/mine").get_json()["tickets"] == [] or \
        all(t["event_id"] != eid for t in buyer.get("/api/tickets/mine").get_json()["tickets"])


def test_webhook_signature(app, student, mod, monkeypatch):
    secret = "sk_test_webhook"
    monkeypatch.setattr(mod, "PAYSTACK_SECRET_KEY", secret)
    monkeypatch.setattr(mod, "paystack_request", lambda m, p, payload=None: {"status": True, "data": {"authorization_url": "https://x"}})
    eid = make_event(student, price=1200)
    buyer, _ = new_student(app)
    buyer.post(f"/api/events/{eid}/checkout", json={})
    conn = mod.get_db()
    ref = conn.execute("SELECT reference FROM tickets WHERE event_id=?", (eid,)).fetchone()["reference"]
    conn.close()
    body = json.dumps({"event": "charge.success", "data": {"reference": ref, "amount": 120000, "currency": "NGN"}}).encode()

    hook = app.test_client()
    bad = hook.post("/api/payments/webhook", data=body, headers={"X-Paystack-Signature": "0" * 128, "Content-Type": "application/json"})
    assert bad.status_code == 401
    sig = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    ok = hook.post("/api/payments/webhook", data=body, headers={"X-Paystack-Signature": sig, "Content-Type": "application/json"})
    assert ok.status_code == 200
    assert event_json(buyer, eid)["my_ticket"]
    # replaying the same webhook is harmless
    assert hook.post("/api/payments/webhook", data=body, headers={"X-Paystack-Signature": sig, "Content-Type": "application/json"}).status_code == 200
    assert event_json(buyer, eid)["tickets_sold"] == 1
