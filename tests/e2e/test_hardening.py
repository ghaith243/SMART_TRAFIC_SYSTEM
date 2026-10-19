"""Browser hardening checks: logged-out navigation, every button with and without data, deliberate abuse,
and zero console errors. Needs the same environment as test_browser.py (FRONTEND_URL, BACKEND_URL,
ADMIN_EMAIL, ADMIN_PASSWORD, Playwright Chromium). E2E_BACKEND_DOWN=1 enables the outage test, which
expects the backend to be stopped by the caller."""
import json
import os
import time
import uuid
from pathlib import Path

import pytest
import requests

FE = os.environ.get("FRONTEND_URL")
BE = os.environ.get("BACKEND_URL")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
ARTIFACTS = Path(os.environ.get("E2E_ARTIFACTS", "e2e-artifacts"))
SUFFIX = uuid.uuid4().hex[:6]

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not (FE and BE and ADMIN_EMAIL and ADMIN_PASSWORD), reason="E2E env not configured"),
]

playwright = pytest.importorskip("playwright.sync_api")

ADMIN_PATHS = ["/admin", "/admin/", "/admin/routes", "/admin/cameras", "/admin/users"]
PUBLIC_PATHS = ["/", "/login", "/admin/login", "/signup", "/user", "/does-not-exist"]
IGNORED_CONSOLE = ("favicon",)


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
    page.problems = []
    page.on("pageerror", lambda exc: page.problems.append(f"pageerror: {exc}"))
    page.on("console", lambda msg: page.problems.append(f"console.{msg.type}: {msg.text}")
            if msg.type == "error" and not any(k in msg.text for k in IGNORED_CONSOLE) else None)
    page.on("dialog", lambda d: (page.problems.append(f"dialog: {d.message}"), d.dismiss()))
    yield page
    context.close()


def api_admin():
    r = requests.post(f"{BE}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10, verify=False)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['token']['access_token']}"}


def display(page, selector):
    return page.evaluate(f"() => getComputedStyle(document.querySelector('{selector}')).display")


def login(page, email, password, path="/login"):
    page.goto(f"{FE}{path}")
    page.wait_for_selector("#login-submit", state="visible")
    page.fill("#login-email", email)
    page.fill("#login-password", password)
    page.click("#login-submit")


def wait_text(page, selector, text, timeout=15000):
    page.wait_for_function(
        "([s, t]) => (document.querySelector(s) || {}).textContent?.includes(t)", arg=[selector, text], timeout=timeout
    )


def test_logged_out_nothing_private_is_shown(page):
    for path in ADMIN_PATHS + PUBLIC_PATHS:
        page.goto(f"{FE}{path}")
        page.wait_for_load_state("networkidle")
        time.sleep(0.5)
        assert display(page, "#admin-container") == "none", path
        assert display(page, "#user-container") == "none", path
        assert "annotated-stream" not in page.content(), path
        if path in ("/", "/admin"):
            assert display(page, "#page-splash") == "flex", path
            page.wait_for_url("**/login", timeout=10000)  # splash redirects after 4 s
        elif path == "/signup":
            assert display(page, "#page-signup") == "block"
        else:
            assert display(page, "#page-login") == "block", path
    # Direct callback calls without a session never return private data.
    deps = requests.get(f"{FE}/_dash-dependencies", timeout=10, verify=False).json()
    for output in ("routes-table-body.children", "users-table-body.children", "cameras-tiles.children"):
        dep = next(d for d in deps if output in d["output"])
        outputs = [{"id": o.rsplit(".", 1)[0].split("@")[0], "property": o.rsplit(".", 1)[1].split("@")[0]} for o in dep["output"].strip(".").split("...")]
        inputs = [[] if isinstance(i["id"], dict) else {"id": i["id"], "property": i["property"], "value": "/admin/users"} for i in dep["inputs"]]
        state = [[] if isinstance(i["id"], dict) else {"id": i["id"], "property": i["property"], "value": None} for i in dep["state"]]
        r = requests.post(f"{FE}/_dash-update-component", json={"output": dep["output"], "outputs": outputs, "inputs": inputs, "state": state, "changedPropIds": ["url.pathname"]}, timeout=20, verify=False)
        assert r.status_code in (200, 204)
        assert "@example.com" not in r.text and "annotated-stream" not in r.text, output
    assert not page.problems, page.problems


def test_admin_every_button_without_and_with_data(page):
    headers = api_admin()
    login(page, ADMIN_EMAIL, ADMIN_PASSWORD, "/admin/login")
    page.wait_for_url("**/admin/routes", timeout=20000)
    page.wait_for_selector("#routes-table-body", timeout=15000)

    # --- empty states
    existing = requests.get(f"{BE}/routes/", timeout=10, verify=False).json()
    if not existing:
        wait_text(page, "#routes-table-body", "No routes found")
    page.click("#sidebar-toggle")
    page.wait_for_selector("#app-shell:not(.sidebar-open)", state="attached")
    page.click("#sidebar-toggle")
    page.wait_for_selector("#app-shell.sidebar-open", state="attached")
    page.click("#admin-profile-btn")
    page.wait_for_selector("#admin-profile-menu.open", state="attached")
    page.click("#admin-profile-btn")
    page.wait_for_selector("#admin-profile-menu:not(.open)", state="attached")
    page.fill("#route-search", "zzz-nothing-matches")
    wait_text(page, "#routes-table-body", "No routes found")
    page.fill("#route-search", "")

    page.click("#open-add-route-modal-btn")
    page.wait_for_selector("#add-route-modal:not(.hidden)")
    page.click("#close-add-route-modal-btn")
    page.wait_for_selector("#add-route-modal.hidden", state="attached")
    page.click("#open-add-route-modal-btn")
    page.click("#cancel-add-route-modal-btn")
    page.wait_for_selector("#add-route-modal.hidden", state="attached")
    page.click("#open-add-route-modal-btn")
    page.click("#confirm-add-route-modal-btn")  # empty form
    wait_text(page, "#routes-feedback-message", "Route ID and name are required")
    page.click("#ok-routes-feedback-modal-btn")
    page.wait_for_selector("#routes-feedback-modal.hidden", state="attached")

    page.click("#nav-cameras")
    page.wait_for_url("**/admin/cameras")
    page.wait_for_selector("#open-add-camera-modal-btn", timeout=15000)
    page.click("#open-add-camera-modal-btn")
    page.wait_for_selector("#add-camera-modal:not(.hidden)")
    page.click("#close-add-camera-modal-btn")
    page.wait_for_selector("#add-camera-modal.hidden", state="attached")
    page.click("#open-add-camera-modal-btn")
    page.click("#cancel-add-camera-modal-btn")
    page.wait_for_selector("#add-camera-modal.hidden", state="attached")
    page.click("#open-add-camera-modal-btn")
    page.click("#confirm-add-camera-modal-btn")  # empty form
    wait_text(page, "#cameras-feedback-message", "Please fill all required camera fields")
    page.click("#ok-cameras-feedback-modal-btn")
    page.fill("#cameras-search", "zzz-nothing")
    time.sleep(1)
    assert "annotated-stream" not in page.inner_html("#cameras-tiles")
    page.fill("#cameras-search", "")

    page.click("#nav-users")
    page.wait_for_url("**/admin/users")
    page.fill("#users-search", "zzz-nothing-matches")
    wait_text(page, "#users-table-body", "No users found")
    page.fill("#users-search", "")

    # --- with data: 7 routes (pagination), an XSS attempt in a name, one camera
    ids = [f"HRD{SUFFIX}-{i}" for i in range(7)]
    for i, rid in enumerate(ids):
        name = "<img src=x onerror=alert('xss')>" if i == 0 else f"Hardening route {i}"
        assert requests.post(f"{BE}/routes/", json={"id": rid, "name": name, "lanes": i}, headers=headers, timeout=10, verify=False).status_code == 201
    cam_code = f"HRDCAM{SUFFIX}"
    assert requests.post(f"{BE}/cameras/", json={"camera_code": cam_code, "name": "Hardening <b>cam</b>", "route_id": ids[1], "source_type": "local",
                                                 "source_url": "cam1_day.mp4", "is_active": True}, headers=headers, timeout=10, verify=False).status_code == 201
    try:
        page.click("#nav-routes")
        page.wait_for_url("**/admin/routes")
        page.fill("#route-search", f"HRD{SUFFIX}")
        wait_text(page, "#routes-table-body", f"HRD{SUFFIX}-0")
        assert page.locator("#routes-table-body tr").count() == 5  # PAGE_SIZE
        assert "<img src=x" in page.inner_text("#routes-table-body")  # rendered as text, never as HTML
        page.click("#routes-pagination-wrapper >> text=Next")
        wait_text(page, "#routes-table-body", f"HRD{SUFFIX}-5")
        assert page.locator("#routes-table-body tr").count() == 2
        page.click("#routes-pagination-wrapper >> text=Previous")
        wait_text(page, "#routes-table-body", f"HRD{SUFFIX}-0")
        page.click("#routes-pagination-wrapper >> text=2")
        wait_text(page, "#routes-table-body", f"HRD{SUFFIX}-6")
        page.click("#routes-pagination-wrapper >> text=1")
        wait_text(page, "#routes-table-body", f"HRD{SUFFIX}-1")

        page.locator("#routes-table-body .btn-edit").first.click()
        page.wait_for_selector("#edit-route-modal:not(.hidden)")
        assert page.input_value("#edit-route-id").startswith(f"HRD{SUFFIX}")
        page.click("#cancel-edit-route-modal-btn")
        page.wait_for_selector("#edit-route-modal.hidden", state="attached")
        page.locator("#routes-table-body .btn-edit").first.click()
        page.fill("#edit-route-description", "d" * 2100)  # longer than the API allows
        page.click("#confirm-edit-route-modal-btn")
        wait_text(page, "#routes-feedback-message", "Failed to update route")
        assert "at most 2000" in page.inner_text("#routes-feedback-message")
        page.click("#ok-routes-feedback-modal-btn")
        page.locator("#routes-table-body .btn-delete").first.click()
        page.wait_for_selector("#confirm-delete-route-modal:not(.hidden)")
        page.click("#cancel-delete-route-modal-btn")
        page.wait_for_selector("#confirm-delete-route-modal.hidden", state="attached")
        page.fill("#route-search", "")

        page.click("#nav-cameras")
        page.wait_for_url("**/admin/cameras")
        page.fill("#cameras-search", cam_code)
        wait_text(page, "#cameras-tiles", "Hardening <b>cam</b>")
        assert "annotated-stream" in page.inner_html("#cameras-tiles")
        page.locator("#cameras-tiles .btn-edit").first.click()
        page.wait_for_selector("#edit-camera-modal:not(.hidden)")
        assert page.input_value("#edit-camera-code") == cam_code
        page.click("#cancel-edit-camera-modal-btn")
        page.wait_for_selector("#edit-camera-modal.hidden", state="attached")
        page.locator("#cameras-tiles .btn-delete").first.click()
        page.wait_for_selector("#confirm-delete-camera-modal:not(.hidden)")
        page.click("#cancel-delete-camera-modal-btn")
        page.wait_for_selector("#confirm-delete-camera-modal.hidden", state="attached")
        page.screenshot(path=str(ARTIFACTS / "hardening-admin-cameras.png"))
    finally:
        requests.delete(f"{BE}/cameras/{cam_code}", headers=headers, timeout=30, verify=False)
        for rid in ids:
            requests.delete(f"{BE}/routes/{rid}", headers=headers, timeout=30, verify=False)

    page.click("#admin-profile-btn")
    page.click("#logout-btn-admin")
    page.wait_for_url("**/admin/login")
    assert not page.problems, page.problems


def test_user_every_button(page):
    requests.post(f"{BE}/auth/signup", json={"username": f"hrd{SUFFIX}", "email": f"hrd{SUFFIX}@example.com", "password": "secret123"}, timeout=10, verify=False)
    login(page, f"hrd{SUFFIX}@example.com", "secret123")
    page.wait_for_url("**/user", timeout=20000)
    page.wait_for_selector(".leaflet-container", state="visible", timeout=15000)

    page.click("#user-notifications-btn")  # no handler: must not throw
    page.click("#user-profile-btn")
    page.click("#user-profile-btn")

    page.click("#user-location-search-btn")  # empty query
    wait_text(page, "#user-location-search-error", "Type a location first")
    page.click("#user-location-directions-btn")
    page.wait_for_selector("#user-location-start", state="visible")
    page.wait_for_load_state("networkidle")
    page.click("#user-location-swap-btn")
    page.wait_for_load_state("networkidle")  # the swap callback rewrites both inputs
    time.sleep(0.5)
    page.fill("#user-location-search", "qzxjvkq nowhere 1234567")
    page.click("#user-location-search-btn")
    page.wait_for_function(
        "() => { const t = document.querySelector('#user-location-search-error').textContent; return t.length > 0 && !t.includes('Type a location'); }",
        timeout=30000,
    )
    shown = page.inner_text("#user-location-search-error")
    assert any(t in shown for t in ("Location not found", "point de depart", "unavailable", "introuvable")), shown
    page.click("text=Your location")  # geolocation is denied in headless mode
    time.sleep(2)

    page.click("#chatbot-toggle-btn")
    page.click("#chatbot-send-btn")  # empty message is caught client-side
    wait_text(page, "#chatbot-response-text", "Type a question first")
    page.fill("#chatbot-message", "trafic sur la route R-QUI-N-EXISTE-PAS dans 15 min")
    page.click("#chatbot-send-btn")
    wait_text(page, "#chatbot-response-text", "Je peux aider")
    page.fill("#chatbot-message", "x" * 600)  # longer than the API accepts
    page.click("#chatbot-send-btn")
    time.sleep(2)
    assert page.inner_text("#chatbot-response-text")  # readable message, no crash
    page.click("#chatbot-close-btn")
    page.screenshot(path=str(ARTIFACTS / "hardening-user.png"))

    page.click("#user-profile-btn")
    page.click("#logout-btn-user")
    page.wait_for_url("**/login")
    assert not page.problems, page.problems


def test_deliberate_abuse_is_rejected_cleanly():
    s = requests.Session()
    s.verify = False
    headers = api_admin()
    # Oversized bodies are refused before parsing (API and UI).
    big = {"message": "x" * (2 * 1024 * 1024)}
    assert s.post(f"{BE}/chat/ask", json=big, timeout=30).status_code == 413
    assert s.post(f"{FE}/_dash-update-component", data=json.dumps(big), headers={"Content-Type": "application/json"}, timeout=30).status_code == 413
    # Malformed JSON / garbage payloads.
    assert s.post(f"{BE}/chat/ask", data="{not json", headers={"Content-Type": "application/json"}, timeout=10).status_code == 422
    assert s.post(f"{FE}/_dash-update-component", data="{not json", headers={"Content-Type": "application/json"}, timeout=10).status_code in (400, 415, 422, 500)
    assert s.post(f"{FE}/_dash-update-component", json={"output": "nope.children", "inputs": [], "changedPropIds": []}, timeout=10).status_code in (400, 404, 500)
    assert s.get(f"{FE}/_dash-dependencies", timeout=10).status_code == 200  # still alive
    # Path traversal and odd identifiers.
    traversal = s.get(f"{BE}/cameras/..%2F..%2Fetc%2Fpasswd", timeout=10)
    assert traversal.status_code in (200, 400, 404, 422) and "root:" not in traversal.text  # 200 = the SPA shell, never a file
    assert s.get(f"{BE}/static/../backend/main.py", timeout=10).status_code in (404, 400)
    assert s.get(f"{BE}/routes/%00", timeout=10).status_code in (404, 400, 422)
    assert s.get(f"{BE}/does-not-exist", timeout=10).status_code == 404
    # Validation errors come back as structured 422, never as 500.
    assert s.post(f"{BE}/routes/", json={"id": "x" * 500, "name": "n"}, headers=headers, timeout=10).status_code == 422
    assert s.post(f"{BE}/map/path", json={"start_node_id": "abc", "end_node_id": None}, timeout=10).status_code == 422
    assert s.get(f"{BE}/map/nearest", params={"lat": 1e308, "lon": -1e308}, timeout=10).status_code in (404, 422)
    assert s.get(f"{BE}/health", timeout=10).json() == {"status": "ok"}
    # Private endpoints stay private without a token.
    assert s.get(f"{BE}/users/", timeout=10).status_code == 401


@pytest.mark.skipif(os.environ.get("E2E_BACKEND_DOWN") != "1", reason="run with the backend stopped")
def test_backend_outage_is_reported_not_crashing(page):
    # The session cookie is still valid; the UI must show readable errors and stay usable.
    page.goto(f"{FE}/login")
    page.wait_for_selector("#login-submit", state="visible")
    page.fill("#login-email", ADMIN_EMAIL)
    page.fill("#login-password", ADMIN_PASSWORD)
    page.click("#login-submit")
    wait_text(page, "#login-error", "Cannot reach the server", timeout=30000)
    assert not page.problems, page.problems
