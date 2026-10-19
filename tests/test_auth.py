import hashlib
import time

import jwt

from backend import init_db, models
from backend.config import settings
from backend.utils.security import create_access_token, decode_token_payload, needs_rehash

from conftest import login, make_user


def test_signup_creates_regular_user_even_if_role_is_requested(client):
    response = client.post(
        "/auth/signup",
        json={"username": "wannabe", "email": "wannabe@example.com", "password": "secret123", "role": "admin"},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["role"] == "user"
    assert body["destination"] == "/user"
    assert "hashed_password" not in body["user"]

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {body['token']['access_token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "wannabe"


def test_email_is_normalized_and_unique_case_insensitively(client, db):
    response = client.post(
        "/auth/signup",
        json={"username": "casey", "email": "  Casey@Example.COM ", "password": "secret123"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["user"]["email"] == "casey@example.com"

    duplicate = client.post(
        "/auth/signup",
        json={"username": "casey2", "email": "CASEY@example.com", "password": "secret123"},
    )
    assert duplicate.status_code == 400

    assert client.post("/auth/login", json={"email": "CASEY@EXAMPLE.COM", "password": "secret123"}).status_code == 200
    assert client.post("/auth/login", json={"username": "casey", "password": "secret123"}).status_code == 200


def test_legacy_rows_differing_only_by_case_prefer_the_exact_spelling(client, db):
    from backend.utils.security import hash_password

    # Rows created before e-mail normalization: both match lower(email) = dup@example.com.
    db.add(models.User(username="dup_upper", email="Dup@Example.com", hashed_password=hash_password("upperpass"), role="user"))
    db.add(models.User(username="dup_lower", email="dup@example.com", hashed_password=hash_password("lowerpass"), role="user"))
    db.commit()
    logged = client.post("/auth/login", json={"email": "dup@example.com", "password": "lowerpass"})
    assert logged.status_code == 200 and logged.json()["user"]["username"] == "dup_lower"
    assert client.post("/auth/login", json={"email": "DUP@example.com", "password": "upperpass"}).status_code == 401


def test_login_rejects_bad_password_and_inactive_accounts(client, admin_headers):
    make_user("sleepy", "sleepy@example.com", "secret123", is_active=False)
    assert client.post("/auth/login", json={"email": "sleepy@example.com", "password": "secret123"}).status_code == 401
    assert client.post("/auth/login", json={"email": "root@example.com", "password": "nope"}).status_code == 401
    assert client.post("/auth/login", json={"email": "ghost@example.com", "password": "nope"}).status_code == 401
    # Same message for unknown account and wrong password (no user enumeration through the login form).
    wrong = client.post("/auth/login", json={"email": "root@example.com", "password": "nope"}).json()
    unknown = client.post("/auth/login", json={"email": "ghost@example.com", "password": "nope"}).json()
    assert wrong == unknown


def test_legacy_sha256_hash_is_accepted_and_upgraded_on_login(client, db):
    salt = "abcd"
    legacy = f"{salt}${hashlib.sha256((salt + 'secret123').encode()).hexdigest()}"
    db.add(models.User(username="oldtimer", email="old@example.com", hashed_password=legacy, role="user"))
    db.commit()
    assert needs_rehash(legacy)

    assert client.post("/auth/login", json={"username": "oldtimer", "password": "secret123"}).status_code == 200
    db.expire_all()
    stored = db.query(models.User).filter_by(username="oldtimer").one().hashed_password
    assert stored.startswith("pbkdf2_sha256$")
    assert not needs_rehash(stored)
    assert client.post("/auth/login", json={"username": "oldtimer", "password": "secret123"}).status_code == 200


def test_expired_forged_and_orphan_tokens_are_rejected(client, db, admin_headers):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    assert client.get("/auth/me", headers=admin_headers).status_code == 200

    expired = create_access_token("root_admin", "admin", expires_minutes=-1)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    forged = jwt.encode({"sub": "root_admin", "role": "admin"}, "wrong-secret", algorithm=settings.JWT_ALGORITHM)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401

    orphan = create_access_token("nobody-here", "admin")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {orphan}"}).status_code == 401

    make_user("deactivated", "deact@example.com", "secret123")
    headers = login(client, "secret123", username="deactivated")
    db.query(models.User).filter_by(username="deactivated").update({"is_active": False})
    db.commit()
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_logout_revokes_the_token_until_it_expires(client):
    make_user("leaver", "leaver@example.com", "secret123")
    headers = login(client, "secret123", username="leaver")
    assert client.get("/auth/me", headers=headers).status_code == 200
    assert client.post("/auth/logout", headers=headers).status_code == 204
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert client.post("/auth/logout", headers=headers).status_code == 401
    assert client.post("/auth/logout").status_code == 401
    # A fresh login issues a different token (new jti) that works again.
    assert client.get("/auth/me", headers=login(client, "secret123", username="leaver")).status_code == 200


def test_token_lifetime_does_not_depend_on_the_host_timezone(monkeypatch):
    monkeypatch.setenv("TZ", "Africa/Tunis")
    time.tzset()
    try:
        payload = decode_token_payload(create_access_token("u", "user", expires_minutes=60))
        assert 3590 <= payload["exp"] - time.time() <= 3600
        assert payload["jti"]
    finally:
        monkeypatch.delenv("TZ", raising=False)
        time.tzset()


def test_signup_input_validation(client):
    base = {"username": "validname", "email": "valid@example.com", "password": "secret123"}
    assert client.post("/auth/signup", json={**base, "password": "short12"}).status_code == 422  # 7 chars
    assert client.post("/auth/signup", json={**base, "password": "x" * 1025}).status_code == 422
    assert client.post("/auth/signup", json={**base, "username": "ab"}).status_code == 422
    assert client.post("/auth/signup", json={**base, "username": "   "}).status_code == 422
    assert client.post("/auth/signup", json={**base, "email": "not-an-email"}).status_code == 422
    assert client.post("/auth/login", json={"password": "secret123"}).status_code == 422


def test_long_passphrases_are_accepted(client):
    passphrase = "correct horse battery staple " * 10  # 290 characters
    response = client.post("/auth/signup", json={"username": "longpass", "email": "long@example.com", "password": passphrase})
    assert response.status_code == 201, response.text
    assert client.post("/auth/login", json={"username": "longpass", "password": passphrase}).status_code == 200
    assert client.post("/auth/login", json={"username": "longpass", "password": passphrase[:-1]}).status_code == 401


def test_ensure_admin_is_idempotent_and_case_insensitive(db, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_USERNAME", "caseadmin")
    monkeypatch.setattr(settings, "ADMIN_EMAIL", "caseadmin@example.com")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "adminpass123")

    # An old mixed-case row with the same mailbox must not crash the startup.
    db.add(models.User(username="old_mixed", email="CaseAdmin@Example.com", hashed_password="x$y", role="user"))
    db.commit()
    init_db.ensure_admin()
    assert db.query(models.User).filter_by(username="caseadmin").count() == 0

    db.query(models.User).filter_by(username="old_mixed").delete()
    db.commit()
    init_db.ensure_admin()
    init_db.ensure_admin()
    admins = db.query(models.User).filter_by(username="caseadmin").all()
    assert len(admins) == 1 and admins[0].role == "admin" and admins[0].email == "caseadmin@example.com"
    db.query(models.User).filter_by(username="caseadmin").delete()
    db.commit()
