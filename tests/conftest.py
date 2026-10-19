"""Shared fixtures.

Backend tests DROP every application table of the configured database. They therefore refuse to run
unless ALLOW_DESTRUCTIVE_TESTS=1 is set explicitly (see README, "Tests"). The frontend and browser
suites only talk to a running stack over HTTP and never touch the database directly.
"""
import os

import pytest

# Must be set before the backend package is imported.
os.environ.setdefault("GRAPH_CACHE_TTL_SEC", "0")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-not-for-production")
os.environ.setdefault("API_DOCS_ENABLED", "true")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from backend import init_db, models  # noqa: E402
from backend.database import SessionLocal, engine  # noqa: E402
from backend.services.redis_camera_service import redis_client  # noqa: E402
from backend.utils.security import hash_password  # noqa: E402


@pytest.fixture(scope="session")
def clean_database():
    if os.environ.get("ALLOW_DESTRUCTIVE_TESTS") != "1":
        pytest.exit(
            "Refusing to run the backend tests: they drop every table. Point DATABASE_URL and REDIS_URL "
            "to a disposable database and set ALLOW_DESTRUCTIVE_TESTS=1.",
            returncode=3,
        )
    with engine.begin() as conn:
        for table in models.Base.metadata.sorted_tables:
            conn.execute(text(f'DROP TABLE IF EXISTS "{table.name}" CASCADE'))
    redis_client.flushdb()
    init_db.main()
    init_db.main()  # must be idempotent (runs at every container start)
    yield


@pytest.fixture(scope="session")
def client(clean_database):
    from backend.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db(clean_database):
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def make_user(username, email, password, role="user", is_active=True):
    session = SessionLocal()
    try:
        user = models.User(
            username=username,
            email=email.lower(),
            hashed_password=hash_password(password),
            role=role,
            is_active=is_active,
        )
        session.add(user)
        session.commit()
        return user.id
    finally:
        session.close()


def login(client, password, email=None, username=None):
    payload = {"password": password}
    if email:
        payload["email"] = email
    if username:
        payload["username"] = username
    response = client.post("/auth/login", json=payload)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client):
    make_user("root_admin", "root@example.com", "adminpass123", role="admin")
    return login(client, "adminpass123", email="root@example.com")


@pytest.fixture(scope="session")
def user_headers(client):
    response = client.post(
        "/auth/signup",
        json={"username": "plain_user", "email": "plain@example.com", "password": "userpass123"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']['access_token']}"}


@pytest.fixture(scope="session")
def route(client, admin_headers):
    response = client.post("/routes/", json={"id": "FIX_R1", "name": "Fixture route"}, headers=admin_headers)
    assert response.status_code == 201, response.text
    return response.json()
