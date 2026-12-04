"""Core features from Phases 1–3, admin access control and privacy-first analytics."""
from datetime import date, timedelta

from conftest import new_student

FUTURE = (date.today() + timedelta(days=10)).isoformat()


def test_create_like_comment_and_delete_event(app):
    owner, _ = new_student(app)
    r = owner.post("/api/events", json={"title": "Flask Study Jam", "starts_at": f"{FUTURE}T10:00",
                                        "location": "Nile University", "category": "Tech",
                                        "description": "Build a REST API together."})
    eid = r.get_json()["id"]
    fan, _ = new_student(app)
    assert fan.post(f"/api/events/{eid}/rsvp").get_json()["ok"]
    assert fan.post("/api/likes", json={"item_type": "event", "item_id": eid}).get_json()["ok"]
    assert fan.post("/api/comments", json={"item_type": "event", "item_id": eid, "content": "See you there!"}).get_json()["ok"]
    ev = next(e for e in fan.get("/api/events").get_json()["events"] if e["id"] == eid)
    assert ev["rsvp_count"] == 1 and ev["like_count"] == 1 and ev["comment_count"] == 1
    assert fan.delete(f"/api/events/{eid}").status_code == 403           # not the owner
    assert owner.delete(f"/api/events/{eid}").get_json()["ok"]


def test_user_content_is_escaped_on_share_page(app):
    owner, _ = new_student(app)
    eid = owner.post("/api/events", json={"title": "<script>alert(1)</script> Party", "starts_at": FUTURE,
                                          "location": "Garki", "description": "Totally safe event description"}).get_json()["id"]
    html = app.test_client().get(f"/share/event/{eid}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_internships_and_leaderboard_apis(demo):
    jobs = demo.get("/api/internships").get_json()
    assert jobs["ok"] and len(jobs["internships"]) >= 5
    assert demo.get("/api/leaderboard").get_json()["ok"]


def test_ai_assistant_offline_engine(demo):
    r = demo.post("/api/assistant", json={"message": "Give me a study plan for exams"})
    assert r.status_code == 200 and r.get_json()["ok"]


def test_admin_endpoints_are_staff_only(student, admin):
    for path in ("/api/admin/overview", "/api/admin/traffic"):
        assert student.get(path).status_code == 403
        assert admin.get(path).status_code == 200
    k = admin.get("/api/admin/overview").get_json()["kpis"]
    assert "tickets_sold" in k and "revenue_naira" in k


def test_analytics_are_cookieless_and_skip_bots(app, admin, mod):
    browser = app.test_client()
    app.config["TESTING"] = False          # the logger ignores test traffic by default
    try:
        before = admin.get("/api/admin/traffic").get_json()["totals"]["all_time"]
        r = browser.get("/", headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14) Mobile", "Referer": "https://twitter.com/x"})
        assert "Set-Cookie" not in r.headers                                 # no tracking cookie for visitors
        browser.get("/", headers={"User-Agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"})   # bot: ignored
        browser.get("/api/events", headers={"User-Agent": "Mozilla/5.0"})                            # API: ignored
        d = admin.get("/api/admin/traffic").get_json()
    finally:
        app.config["TESTING"] = True
    assert d["totals"]["all_time"] == before + 1
    assert any(x["label"] == "mobile" for x in d["devices"])
    assert any(x["label"] == "twitter.com" for x in d["referrers"])
    conn = mod.get_db()
    cols = [c[1] for c in conn.execute("PRAGMA table_info(page_views)")]
    conn.close()
    assert "ip" not in cols                                                  # raw IPs are never stored


def test_security_headers_and_cookie_flags(app):
    c = app.test_client()
    r = c.post("/api/login", json={"email": "team@abujacampusconnect.ng", "password": "demo1234"})
    cookie = r.headers.get("Set-Cookie", "")
    assert "HttpOnly" in cookie
    page = c.get("/dashboard")
    assert page.headers.get("X-Content-Type-Options") == "nosniff"
