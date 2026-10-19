import pytest

from backend import models

from conftest import login, make_user

CAMERA = {
    "camera_code": "AUTHZ_CAM",
    "name": "Authz cam",
    "route_id": "FIX_R1",
    "source_type": "local",
    "source_url": "cam1_day.mp4",
    "is_active": False,
}


@pytest.mark.parametrize(
    "method,path,payload",
    [
        ("post", "/routes/", {"id": "AUTHZ_R", "name": "x"}),
        ("put", "/routes/FIX_R1", {"lanes": 2}),
        ("delete", "/routes/FIX_R1", None),
        ("post", "/cameras/", CAMERA),
        ("put", "/cameras/AUTHZ_CAM", {"name": "y"}),
        ("delete", "/cameras/AUTHZ_CAM", None),
        ("post", "/cameras/AUTHZ_CAM/start-live", None),
        ("post", "/cameras/AUTHZ_CAM/stop-live", None),
        ("get", "/users/", None),
    ],
)
def test_write_endpoints_require_an_admin(client, route, user_headers, method, path, payload):
    anonymous = client.request(method.upper(), path, json=payload)
    assert anonymous.status_code == 401, (path, anonymous.text)
    assert anonymous.headers.get("www-authenticate") == "Bearer"

    as_user = client.request(method.upper(), path, json=payload, headers=user_headers)
    assert as_user.status_code == 403, (path, as_user.text)


def test_admin_can_write_and_reads_stay_public(client, route, admin_headers):
    assert client.post("/cameras/", json=CAMERA, headers=admin_headers).status_code == 201
    assert client.put("/cameras/AUTHZ_CAM", json={"name": "renamed"}, headers=admin_headers).status_code == 200
    assert client.post("/cameras/AUTHZ_CAM/start-live", headers=admin_headers).status_code == 202

    assert client.get("/routes/").status_code == 200
    assert client.get("/cameras/").status_code == 200
    assert client.get("/cameras/AUTHZ_CAM").status_code == 200
    assert client.get("/map/nodes").status_code == 200
    assert client.post("/chat/ask", json={"message": "bonjour"}).status_code == 200

    assert client.delete("/cameras/AUTHZ_CAM", headers=admin_headers).status_code == 204


def test_role_is_read_from_the_database_not_from_the_token(client, db):
    make_user("temp_admin", "temp_admin@example.com", "secret123", role="admin")
    headers = login(client, "secret123", username="temp_admin")
    assert client.get("/users/", headers=headers).status_code == 200

    db.query(models.User).filter_by(username="temp_admin").update({"role": "user"})
    db.commit()
    # The token still says "admin"; the backend must not trust it.
    assert client.get("/users/", headers=headers).status_code == 403


def test_user_listing_hides_secrets_and_admins_by_default(client, admin_headers):
    users = client.get("/users/", headers=admin_headers).json()
    assert users, "fixture users expected"
    assert all("hashed_password" not in u and "password" not in u for u in users)
    assert all(u["role"] != "admin" for u in users)

    with_admins = client.get("/users/", params={"include_admin": "true"}, headers=admin_headers).json()
    assert any(u["role"] == "admin" for u in with_admins)
