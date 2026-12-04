"""Every public page renders, and the launch files (PWA + SEO) are valid."""
import json
import xml.etree.ElementTree as ET

import pytest


@pytest.mark.parametrize("path", ["/", "/login", "/register", "/offline", "/share/event/1"])
def test_public_pages_render(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert b"Abuja Campus Connect" in r.data


def test_health(client):
    d = client.get("/health").get_json()
    assert d["status"] == "ok"


def test_404_uses_branded_page(client):
    r = client.get("/definitely-not-a-page")
    assert r.status_code == 404
    assert b"Abuja Campus Connect" in r.data


@pytest.mark.parametrize("path", ["/dashboard", "/tickets", "/internships", "/leaderboard", "/assistant", "/messages", "/settings"])
def test_private_pages_redirect_to_login(client, path):
    r = client.get(path)
    assert r.status_code in (302, 303)
    assert "/login" in r.headers["Location"]


@pytest.mark.parametrize("path", ["/dashboard", "/tickets", "/internships", "/leaderboard", "/assistant", "/messages", "/settings"])
def test_private_pages_render_when_signed_in(demo, path):
    r = demo.get(path)
    assert r.status_code == 200
    assert b'rel="manifest"' in r.data            # PWA head on every page


def test_manifest_is_installable(client):
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200 and r.mimetype == "application/manifest+json"
    m = json.loads(r.data)
    assert m["display"] == "standalone" and m["start_url"].startswith("/")
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes
    assert any(i.get("purpose") == "maskable" for i in m["icons"])
    for icon in m["icons"]:
        assert client.get(icon["src"]).status_code == 200


def test_service_worker_served_from_root(client):
    r = client.get("/sw.js")
    assert r.status_code == 200
    assert "javascript" in r.mimetype
    assert r.headers.get("Service-Worker-Allowed") == "/"
    assert b"/offline" in r.data


def test_robots_blocks_private_areas(client):
    body = client.get("/robots.txt").get_data(as_text=True)
    for private in ("/api/", "/admin", "/dashboard", "/tickets"):
        assert f"Disallow: {private}" in body
    assert "Sitemap:" in body


def test_sitemap_is_valid_xml(client):
    r = client.get("/sitemap.xml")
    root = ET.fromstring(r.data)
    locs = [el.text for el in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert any(loc.endswith("/") for loc in locs)
    assert any("/share/event/" in loc for loc in locs)
    assert not any("/dashboard" in loc or "/api/" in loc for loc in locs)


def test_home_has_social_and_structured_data(client):
    html = client.get("/").get_data(as_text=True)
    assert 'property="og:image"' in html and "og-image.png" in html
    assert 'name="twitter:card"' in html
    assert '"@type": "WebSite"' in html or '"@type":"WebSite"' in html
    assert client.get("/static/icons/og-image.png").status_code == 200


def test_event_share_page_has_event_schema(client):
    html = client.get("/share/event/1").get_data(as_text=True)
    assert "application/ld+json" in html and "schema.org" in html
    assert "priceCurrency" in html
