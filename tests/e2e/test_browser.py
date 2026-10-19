"""Real-browser checks (Playwright Chromium) of the main admin and user journeys.

Needs FRONTEND_URL, BACKEND_URL, ADMIN_EMAIL, ADMIN_PASSWORD and `playwright install chromium`; skipped otherwise.
Screenshots and timings are written to E2E_ARTIFACTS (default: ./e2e-artifacts).
"""
import json
import os
import time
from pathlib import Path

import pytest
import requests

FE = os.environ.get("FRONTEND_URL")
BE = os.environ.get("BACKEND_URL")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
ARTIFACTS = Path(os.environ.get("E2E_ARTIFACTS", "e2e-artifacts"))

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not (FE and BE and ADMIN_EMAIL and ADMIN_PASSWORD), reason="E2E env not configured"),
]

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture()
def page(browser):
    context = browser.new_context(viewport={"width": 1366, "height": 800}, ignore_https_errors=True)
    page = context.new_page()
    page.console_errors = []
    page.on("pageerror", lambda exc: page.console_errors.append(str(exc)))
    yield page
    context.close()


def shot(page, name):
    page.screenshot(path=str(ARTIFACTS / f"{name}.png"), full_page=False)


def nav_timing(page):
    return page.evaluate(
        "() => { const n = performance.getEntriesByType('navigation')[0]; "
        "return {ttfb: n.responseStart - n.requestStart, dom_content_loaded: n.domContentLoadedEventEnd, load: n.loadEventEnd, "
        "requests: performance.getEntriesByType('resource').length, "
        "transfer_kb: Math.round(performance.getEntriesByType('resource').reduce((a, r) => a + (r.transferSize || 0), 0) / 1024)}; }"
    )


def login(page, email, password, path="/login"):
    page.goto(f"{FE}{path}")
    page.wait_for_selector("#login-submit", state="visible")
    page.fill("#login-email", email)
    page.fill("#login-password", password)
    page.click("#login-submit")


def test_login_page_renders_and_rejects_bad_password(page):
    page.goto(f"{FE}/login")
    page.wait_for_selector("#login-submit", state="visible")
    timing = nav_timing(page)
    (ARTIFACTS / "timing-login.json").write_text(json.dumps(timing))
    assert timing["load"] < 15000
    shot(page, "login")

    page.fill("#login-email", ADMIN_EMAIL)
    page.fill("#login-password", "definitely-wrong")
    page.click("#login-submit")
    page.wait_for_function("document.querySelector('#login-error').textContent.includes('Invalid credentials')", timeout=15000)
    assert not page.console_errors


def test_admin_journey_routes_cameras_users_logout(page):
    login(page, ADMIN_EMAIL, ADMIN_PASSWORD, "/admin/login")
    page.wait_for_url("**/admin/routes", timeout=20000)
    page.wait_for_selector("#admin-container", state="visible")
    page.wait_for_selector("#routes-table-body tr", timeout=15000)
    shot(page, "admin-routes")

    # Add a route through the modal.
    page.click("#open-add-route-modal-btn")
    page.wait_for_selector("#add-route-modal:not(.hidden)")
    page.fill("#add-route-id", "E2E R1")
    page.fill("#add-route-name", "Browser route")
    page.click("#confirm-add-route-modal-btn")
    page.wait_for_function("document.querySelector('#routes-feedback-message').textContent.includes('created successfully')", timeout=15000)
    # Success feedback closes itself after 2.5 s.
    page.wait_for_selector("#routes-feedback-modal.hidden", state="attached", timeout=10000)
    page.wait_for_function("document.querySelector('#routes-table-body').textContent.includes('Browser route')", timeout=15000)
    shot(page, "admin-route-created")

    # Cameras page: tiles render and the add-camera modal stays open across the 10 s refresh.
    page.click("#nav-cameras")
    page.wait_for_url("**/admin/cameras")
    page.wait_for_selector("#open-add-camera-modal-btn", timeout=15000)
    page.click("#open-add-camera-modal-btn")
    page.wait_for_selector("#add-camera-modal:not(.hidden)")
    time.sleep(11)
    assert "hidden" not in page.get_attribute("#add-camera-modal", "class"), "add-camera modal closed itself on refresh"
    page.fill("#add-camera-code", "E2ECAM")
    page.fill("#add-camera-name", "Browser camera")
    page.fill("#add-camera-route-id", "E2E R1")
    page.click("#add-camera-source-type")
    page.click("text=local")
    page.fill("#add-camera-source-url", "cam1_day.mp4")
    page.click("#add-camera-active")
    page.click("text=Inactive")
    page.click("#confirm-add-camera-modal-btn")
    page.wait_for_function("document.querySelector('#cameras-feedback-message').textContent.includes('created successfully')", timeout=15000)
    page.wait_for_selector("#cameras-feedback-modal.hidden", state="attached", timeout=10000)
    page.wait_for_function("document.querySelector('#cameras-tiles').textContent.includes('Browser camera')", timeout=20000)
    shot(page, "admin-cameras")

    # Users page.
    page.click("#nav-users")
    page.wait_for_url("**/admin/users")
    page.wait_for_selector("#users-table-body tr", timeout=15000)
    shot(page, "admin-users")

    # Logout clears the session.
    page.click("#admin-profile-btn")
    page.click("#logout-btn-admin")
    page.wait_for_url("**/admin/login")
    page.wait_for_selector("#page-login", state="visible")
    # The session cookie is gone: a direct visit to an admin page shows the login form again.
    page.goto(f"{FE}/admin/routes")
    page.wait_for_selector("#page-login", state="visible")
    assert page.evaluate("() => getComputedStyle(document.querySelector('#admin-container')).display") == "none"
    assert not page.console_errors, page.console_errors

    # Cleanup through the API.
    token = requests.post(f"{BE}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10, verify=False).json()["token"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    requests.delete(f"{BE}/cameras/E2ECAM", headers=headers, timeout=30, verify=False)
    requests.delete(f"{BE}/routes/E2E%20R1", headers=headers, timeout=30, verify=False)


def test_user_journey_map_and_chatbot(page):
    requests.post(f"{BE}/auth/signup", json={"username": "e2euser", "email": "e2euser@example.com", "password": "secret123"}, timeout=10, verify=False)
    login(page, "e2euser@example.com", "secret123")
    page.wait_for_url("**/user", timeout=20000)
    # The map page is positioned absolutely, so the container itself has no box: check its display.
    page.wait_for_function("getComputedStyle(document.querySelector('#user-container')).display !== 'none'", timeout=15000)
    page.wait_for_selector(".leaflet-container", state="visible", timeout=15000)
    timing = nav_timing(page)
    (ARTIFACTS / "timing-user.json").write_text(json.dumps(timing))
    shot(page, "user-map")

    page.click("#chatbot-toggle-btn")
    page.fill("#chatbot-message", "bonjour")
    page.click("#chatbot-send-btn")
    page.wait_for_function("document.querySelector('#chatbot-response-text').textContent.length > 0", timeout=15000)
    shot(page, "user-chatbot")
    assert not page.console_errors, page.console_errors

    page.click("#user-profile-btn")
    page.click("#logout-btn-user")
    page.wait_for_url("**/login")
