"""Acceptance checks for the public, read-only edition."""

import asyncio
import os
import sys

import pytest
from fastapi.testclient import TestClient

from app.analytics import app


def test_analytics_serves_reviewed_data_without_chat():
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json() == {
            "status": "ok", "edition": "analytics", "repository": "json",
        }
        districts = client.get("/api/v1/districts").json()
        assert districts["metadata"]["active_score_version"] == "punjab-v1"
        assert len(districts["districts"]) == 36
        for slug, literacy in (("lahore", 79.62), ("multan", 61.41)):
            profile = client.get(f"/api/v1/districts/{slug}").json()
            assert round(profile["education"]["literacy_total_pct"], 2) == literacy
            assert profile["score_details"]["education"]["components"]
            assert profile["evidence_anchors"]["education"]

        history = client.get("/api/v1/districts/multan/history").json()
        anchor = history["observations"][0]["anchor_ids"][0]
        evidence = client.get(f"/api/v1/evidence/{anchor}").json()
        assert client.get(evidence["pages"][0]["asset_url"]).headers["content-type"] == "image/png"
        assert 'data-edition="analytics"' in client.get("/static/index.html").text
        for method, route in (
            ("POST", "chat"), ("GET", "models"),
            ("GET", "sessions/demo-session"), ("DELETE", "sessions/demo-session"),
        ):
            assert client.request(method, f"/api/v1/{route}").status_code == 404


@pytest.mark.parametrize("width", [390, 1280])
def test_analytics_browser(width, tmp_path):
    url = os.getenv("GPIS_ANALYTICS_TEST_URL")
    if not url:
        pytest.skip("Set GPIS_ANALYTICS_TEST_URL to the running analytics edition")
    playwright = pytest.importorskip("playwright.sync_api")
    previous_policy = asyncio.get_event_loop_policy()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    try:
        with playwright.sync_playwright() as runtime:
            browser = runtime.chromium.launch(channel=os.getenv("GPIS_BROWSER_CHANNEL", "chrome"))
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors, requests = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda request: requests.append(request.url))
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            expect = playwright.expect
            expect(page.locator(".district-path")).to_have_count(36)
            search = page.locator("#district-query")
            search.fill("Multan")
            search.press("Enter")
            expect(page.locator("#district-name")).to_have_text("Multan")
            page.locator("#open-profile").click()
            expect(page.locator("#chat-form")).to_have_count(0)

            education = page.locator('[data-evidence-category="education"]')
            education.locator(".profile-more > summary").click()
            education.get_by_text("Score details", exact=True).click()
            expect(education).to_contain_text("Total literacy (%): 61.41")
            education.get_by_role("button", name="History and officeholders").click()
            page.get_by_text("Chart and measurement details", exact=True).click()
            expect(page.locator("#historical-content table").first).to_be_visible()
            page.screenshot(path=str(tmp_path / f"profile-{width}.png"), full_page=True)

            page.locator("[data-nav=compare]").click()
            page.locator("#compare-other").select_option("lahore")
            literacy = page.locator("#fact-comparison tbody tr").first
            expect(literacy.locator("td").nth(0)).to_contain_text("61.41%")
            expect(literacy.locator("td").nth(1)).to_contain_text("79.62%")
            ranking = page.locator("#ranking-category").bounding_box()
            panel = page.locator("#ranking-panel").bounding_box()
            assert ranking["x"] + ranking["width"] <= panel["x"] + panel["width"]
            page.screenshot(path=str(tmp_path / f"comparison-{width}.png"), full_page=True)
            literacy.locator("td").nth(1).get_by_role("button").click()
            expect(page.locator(".highlight-cell").filter(has_text="B1284")).to_be_visible()
            official = page.get_by_role("link", name="Open official source")
            expect(official).to_be_visible()
            assert official.get_attribute("href").startswith("https://")
            assert page.request.post(f"{url.rstrip('/')}/api/v1/chat", data={"question": "Test"}).status == 404
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not any("/api/v1/" + route in request for route in ("chat", "models", "sessions") for request in requests)
            assert not errors
            browser.close()
    finally:
        asyncio.set_event_loop_policy(previous_policy)
