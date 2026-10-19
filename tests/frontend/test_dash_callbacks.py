"""Drives the Dash callbacks over HTTP (no browser) against a running frontend + backend.

Needs FRONTEND_URL, BACKEND_URL, ADMIN_EMAIL and ADMIN_PASSWORD; skipped otherwise. Re-runnable:
every record it creates carries a random suffix and is deleted at the end.
"""
import os
import uuid

import pytest
import requests

FE = os.environ.get("FRONTEND_URL")
BE = os.environ.get("BACKEND_URL")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
SUFFIX = uuid.uuid4().hex[:6]

pytestmark = pytest.mark.skipif(
    not (FE and BE and ADMIN_EMAIL and ADMIN_PASSWORD),
    reason="set FRONTEND_URL, BACKEND_URL, ADMIN_EMAIL, ADMIN_PASSWORD to run the Dash callback tests",
)


@pytest.fixture(scope="module")
def deps():
    return requests.get(f"{FE}/_dash-dependencies", timeout=10, verify=False).json()


def _find(deps, output_contains, input_id=None):
    for dep in deps:
        if output_contains in dep["output"] and (input_id is None or any(i["id"] == input_id for i in dep["inputs"])):
            return dep
    raise AssertionError(f"no callback with output {output_contains!r} and input {input_id!r}")


def call(session, dep, values, changed):
    """Fire one Dash callback with the session's cookies; `values` maps 'id.prop' -> value."""

    def fill(items):
        out = []
        for item in items:
            if isinstance(item["id"], dict):
                out.append([])
            else:
                out.append({"id": item["id"], "property": item["property"], "value": values.get(f"{item['id']}.{item['property']}")})
        return out

    outputs = []
    for out in dep["output"].strip(".").split("..."):
        cid, prop = out.rsplit(".", 1)
        outputs.append({"id": cid.split("@")[0], "property": prop.split("@")[0]})
    body = {
        "output": dep["output"],
        "outputs": outputs if dep["output"].startswith("..") else outputs[0],
        "inputs": fill(dep["inputs"]),
        "state": fill(dep["state"]),
        "changedPropIds": [changed],
    }
    return session.post(f"{FE}/_dash-update-component", json=body, timeout=60, verify=False)


def values_of(response):
    return {} if response.status_code == 204 else response.json()["response"]


def do_login(session, deps, email, password, path="/login"):
    return call(session, _find(deps, "login-error.children"), {
        "login-submit.n_clicks": 1, "login-email.value": email, "login-password.value": password, "url.pathname": path,
    }, "login-submit.n_clicks")


@pytest.fixture(scope="module")
def admin(deps):
    session = requests.Session()
    r = do_login(session, deps, ADMIN_EMAIL, ADMIN_PASSWORD, "/admin/login")
    body = values_of(r)
    assert body.get("url", {}).get("pathname") == "/admin/routes", r.text[:300]
    assert "st_session" in session.cookies, "login must set the HttpOnly session cookie"
    yield session
    # cleanup through the API
    token = requests.post(f"{BE}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=10, verify=False).json()["token"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    requests.delete(f"{BE}/cameras/DASHC{SUFFIX}", headers=h, timeout=30, verify=False)
    requests.delete(f"{BE}/routes/DASH%20{SUFFIX}", headers=h, timeout=30, verify=False)


def test_login_errors_are_readable(deps):
    r = do_login(requests.Session(), deps, ADMIN_EMAIL, "wrong")
    assert "Invalid credentials" in r.text
    assert "st_session" not in r.headers.get("set-cookie", "")


def test_session_cookie_is_httponly_and_samesite(deps):
    session = requests.Session()
    r = do_login(session, deps, ADMIN_EMAIL, ADMIN_PASSWORD, "/admin/login")
    cookie = r.headers.get("set-cookie", "")
    assert "st_session=" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Path=/" in cookie


def test_signup_validation_and_redirect(deps):
    s = requests.Session()
    dep = _find(deps, "signup-error.children")
    base = {"signup-submit.n_clicks": 1, "signup-email.value": f"dashbob{SUFFIX}@example.com", "signup-username.value": f"dashbob{SUFFIX}",
            "signup-password.value": "secret123", "signup-confirm-password.value": "secret123"}
    assert "at least 3" in call(s, dep, {**base, "signup-username.value": "bo"}, "signup-submit.n_clicks").text
    assert "at least 8" in call(s, dep, {**base, "signup-password.value": "short12", "signup-confirm-password.value": "short12"}, "signup-submit.n_clicks").text
    assert "do not match" in call(s, dep, {**base, "signup-confirm-password.value": "other"}, "signup-submit.n_clicks").text
    assert values_of(call(s, dep, base, "signup-submit.n_clicks")).get("url", {}).get("pathname") == "/login"


def test_routing_guard_ignores_forged_cookies(deps, admin):
    dep = _find(deps, "admin-container.style")
    forged = requests.Session()
    forged.cookies.set("st_session", "garbage.garbage.garbage")
    shown = values_of(call(forged, dep, {"url.pathname": "/admin/routes"}, "url.pathname"))
    assert shown["admin-container"]["style"]["display"] == "none" and shown["page-login"]["style"]["display"] == "block"
    anonymous = values_of(call(requests.Session(), dep, {"url.pathname": "/admin/routes"}, "url.pathname"))
    assert anonymous["admin-container"]["style"]["display"] == "none"
    real = values_of(call(admin, dep, {"url.pathname": "/admin/routes"}, "url.pathname"))
    assert real["admin-container"]["style"]["display"] == "block"


def test_session_expiry_callback_logs_out_on_dead_cookie(deps):
    dep = _find(deps, "url.pathname", input_id="session-check")
    dead = requests.Session()
    dead.cookies.set("st_session", "expired.garbage.token")
    r = call(dead, dep, {"session-check.n_intervals": 1, "url.pathname": "/user"}, "session-check.n_intervals")
    assert values_of(r)["url"]["pathname"] == "/login"
    assert "st_session=;" in r.headers.get("set-cookie", "") or "Max-Age=0" in r.headers.get("set-cookie", "")
    # Anonymous visitors on public pages are left alone (no redirect in the response).
    untouched = call(requests.Session(), dep, {"session-check.n_intervals": 1, "url.pathname": "/signup"}, "session-check.n_intervals")
    assert untouched.status_code == 204 or "url" not in values_of(untouched)


def test_admin_crud_through_the_ui(deps, admin):
    route_id = f"DASH {SUFFIX}"
    create = _find(deps, "routes-action-done.children", input_id="confirm-add-route-modal-btn")
    route_vals = {"confirm-add-route-modal-btn.n_clicks": 1, "add-route-id.value": route_id, "add-route-name.value": "Dash route",
                  "add-route-lanes.value": "0"}
    assert "created successfully" in call(admin, create, route_vals, "confirm-add-route-modal-btn.n_clicks").text
    assert "should match pattern" in call(admin, create, {**route_vals, "add-route-id.value": "R/1"}, "confirm-add-route-modal-btn.n_clicks").text
    assert "session has expired" in call(requests.Session(), create, route_vals, "confirm-add-route-modal-btn.n_clicks").text

    table = _find(deps, "routes-table-body.children")
    assert "Dash route" in call(admin, table, {"url.pathname": "/admin/routes"}, "url.pathname").text
    anonymous = call(requests.Session(), table, {"url.pathname": "/admin/routes"}, "url.pathname")
    assert anonymous.status_code == 204 or "Dash route" not in anonymous.text

    cam_create = _find(deps, "cameras-action-done.children", input_id="confirm-add-camera-modal-btn")
    cam_vals = {"confirm-add-camera-modal-btn.n_clicks": 1, "add-camera-code.value": f"DASHC{SUFFIX}", "add-camera-name.value": "Dash cam",
                "add-camera-route-id.value": route_id, "add-camera-source-type.value": "local",
                "add-camera-source-url.value": "cam1_day.mp4", "add-camera-active.value": False}
    assert "created successfully" in call(admin, cam_create, cam_vals, "confirm-add-camera-modal-btn.n_clicks").text

    tiles = _find(deps, "cameras-tiles.children")
    on_page = call(admin, tiles, {"url.pathname": "/admin/cameras"}, "url.pathname").text
    assert "annotated-stream" in on_page and "Dash cam" in on_page
    elsewhere = call(admin, tiles, {"url.pathname": "/admin/routes"}, "cameras-interval.n_intervals").text
    assert "annotated-stream" not in elsewhere

    users = _find(deps, "users-table-body.children")
    assert f"dashbob{SUFFIX}@example.com" in call(admin, users, {"url.pathname": "/admin/users"}, "url.pathname").text

    cam_delete = _find(deps, "cameras-action-done.children", input_id="confirm-delete-camera-modal-btn")
    assert "deleted successfully" in call(admin, cam_delete, {"confirm-delete-camera-modal-btn.n_clicks": 1,
                                                              "pending-delete-camera-code.data": f"DASHC{SUFFIX}"}, "confirm-delete-camera-modal-btn.n_clicks").text
    route_delete = _find(deps, "routes-action-done.children", input_id="confirm-delete-route-modal-btn")
    assert "deleted successfully" in call(admin, route_delete, {"confirm-delete-route-modal-btn.n_clicks": 1,
                                                                "pending-delete-route-id.data": route_id}, "confirm-delete-route-modal-btn.n_clicks").text
    assert all(r["id"] != route_id for r in requests.get(f"{BE}/routes/", timeout=10, verify=False).json())


def test_logout_revokes_the_session(deps):
    s = requests.Session()
    do_login(s, deps, ADMIN_EMAIL, ADMIN_PASSWORD, "/admin/login")
    logout = _find(deps, "url.pathname", input_id="logout-btn-admin")
    r = call(s, logout, {"logout-btn-admin.n_clicks": 1, "url.pathname": "/admin/routes"}, "logout-btn-admin.n_clicks")
    assert values_of(r)["url"]["pathname"] == "/admin/login"
    assert "st_session" not in s.cookies or not s.cookies.get("st_session")
    table = _find(deps, "routes-table-body.children")
    after = call(s, table, {"url.pathname": "/admin/routes"}, "url.pathname")
    assert after.status_code == 204 or "routes-table-body" not in values_of(after)
