import ipaddress
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from backend import models
from backend.api.deps import client_ip
from backend.config import settings
from backend.utils import rate_limit

from conftest import make_user


def _user_key(db, email, ip="testclient"):
    user = db.query(models.User).filter_by(email=email).one()
    return f"auth:fail:user:{user.id}:{ip}"


@pytest.fixture(autouse=True)
def _clean_ip_counter():
    rate_limit.reset("auth:ip:testclient")
    yield
    rate_limit.reset("auth:ip:testclient")


def test_account_is_locked_after_repeated_failures_even_with_the_right_password(client, db, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    make_user("bruteforced", "brute@example.com", "secret123")
    rate_limit.reset(_user_key(db, "brute@example.com"))

    for _ in range(3):
        assert client.post("/auth/login", json={"email": "brute@example.com", "password": "wrong"}).status_code == 401

    locked = client.post("/auth/login", json={"email": "Brute@Example.com", "password": "secret123"})
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) >= 1
    assert "Try again" in locked.json()["detail"]
    # Same account through the username also counts as the same account (keyed on the user id).
    assert client.post("/auth/login", json={"username": "bruteforced", "password": "secret123"}).status_code == 429

    # Other accounts are not affected...
    assert client.post("/auth/login", json={"email": "root@example.com", "password": "adminpass123"}).status_code == 200
    # ...and neither is the same account from another client address (attackers cannot lock a victim out).
    from backend.main import app

    with TestClient(app, client=("10.9.9.9", 4321)) as elsewhere:
        assert elsewhere.post("/auth/login", json={"email": "brute@example.com", "password": "secret123"}).status_code == 200
    rate_limit.reset(_user_key(db, "brute@example.com", "10.9.9.9"))

    rate_limit.reset(_user_key(db, "brute@example.com"))
    assert client.post("/auth/login", json={"email": "brute@example.com", "password": "secret123"}).status_code == 200


def test_unknown_accounts_are_throttled_too(client, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 2)
    rate_limit.reset("auth:fail:id:nobody@example.com:testclient")
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 401
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 401
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 429
    rate_limit.reset("auth:fail:id:nobody@example.com:testclient")


def test_successful_login_clears_the_failure_counter(client, db, monkeypatch):
    monkeypatch.setattr(settings, "LOGIN_MAX_FAILURES", 3)
    make_user("resetme", "resetme@example.com", "secret123")
    rate_limit.reset(_user_key(db, "resetme@example.com"))
    for _ in range(2):
        client.post("/auth/login", json={"username": "resetme", "password": "wrong"})
    assert client.post("/auth/login", json={"username": "resetme", "password": "secret123"}).status_code == 200
    for _ in range(2):
        client.post("/auth/login", json={"username": "resetme", "password": "wrong"})
    assert client.post("/auth/login", json={"username": "resetme", "password": "secret123"}).status_code == 200


def test_per_ip_backstop_covers_signup_and_login(client, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_IP_LIMIT_PER_MINUTE", 2)
    rate_limit.reset("auth:fail:id:whoever:testclient")
    assert client.post("/auth/login", json={"username": "whoever", "password": "x"}).status_code == 401
    assert client.post("/auth/login", json={"username": "whoever", "password": "x"}).status_code == 401
    assert client.post("/auth/login", json={"username": "whoever", "password": "x"}).status_code == 429
    signup = client.post("/auth/signup", json={"username": "blocked1", "email": "b1@example.com", "password": "secret123"})
    assert signup.status_code == 429
    rate_limit.reset("auth:fail:id:whoever:testclient")


def test_forwarded_for_is_trusted_only_from_configured_proxies(monkeypatch):
    def request(peer, forwarded=None):
        headers = {"x-forwarded-for": forwarded} if forwarded else {}
        return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)

    monkeypatch.setattr(settings, "TRUSTED_PROXIES", [ipaddress.ip_network("10.0.0.0/8")])
    assert client_ip(request("10.0.0.5", "203.0.113.9, 10.0.0.5")) == "203.0.113.9"
    assert client_ip(request("192.168.1.1", "203.0.113.9")) == "192.168.1.1"  # not a trusted proxy
    assert client_ip(request("10.0.0.5", "not-an-ip")) == "10.0.0.5"
    assert client_ip(request("10.0.0.5")) == "10.0.0.5"
    monkeypatch.setattr(settings, "TRUSTED_PROXIES", [])
    assert client_ip(request("10.0.0.5", "203.0.113.9")) == "10.0.0.5"


def test_backend_rate_limits_per_forwarded_browser_address(client, monkeypatch):
    """Through the Dash frontend every login has the same TCP peer: the forwarded browser IP must be the key."""
    from backend.main import app

    monkeypatch.setattr(settings, "TRUSTED_PROXIES", [ipaddress.ip_network("10.0.0.0/8")])
    monkeypatch.setattr(settings, "AUTH_IP_LIMIT_PER_MINUTE", 1)
    for key in ("auth:ip:203.0.113.1", "auth:ip:203.0.113.2", "auth:ip:10.0.0.7"):
        rate_limit.reset(key)
    with TestClient(app, client=("10.0.0.7", 999)) as proxied:
        first = proxied.post("/auth/login", json={"username": "x", "password": "x"}, headers={"X-Forwarded-For": "203.0.113.1"})
        other = proxied.post("/auth/login", json={"username": "x", "password": "x"}, headers={"X-Forwarded-For": "203.0.113.2"})
        again = proxied.post("/auth/login", json={"username": "x", "password": "x"}, headers={"X-Forwarded-For": "203.0.113.1"})
    assert (first.status_code, other.status_code, again.status_code) == (401, 401, 429)
    for key in ("auth:ip:203.0.113.1", "auth:ip:203.0.113.2", "auth:ip:10.0.0.7"):
        rate_limit.reset(key)


def test_rate_limiter_fails_open_when_redis_is_down(client, admin_headers, monkeypatch):
    class Broken:
        def __getattr__(self, name):
            raise RedisConnectionError("redis down")

    monkeypatch.setattr(rate_limit, "redis_client", Broken())
    assert rate_limit.hit("k", 1, 10).allowed
    assert client.post("/auth/login", json={"email": "root@example.com", "password": "adminpass123"}).status_code == 200


def test_counter_expires_with_the_window():
    rate_limit.reset("window-test")
    assert rate_limit.hit("window-test", 1, 60).allowed
    blocked = rate_limit.hit("window-test", 1, 60)
    assert not blocked.allowed and 1 <= blocked.retry_after <= 60
    assert 0 < rate_limit.redis_client.ttl("ratelimit:window-test") <= 60
    rate_limit.reset("window-test")
    assert rate_limit.hit("window-test", 1, 60).allowed
    rate_limit.reset("window-test")


def test_counter_without_ttl_heals_itself():
    rate_limit.reset("stale-test")
    rate_limit.redis_client.set("ratelimit:stale-test", 5)  # crashed between INCR and EXPIRE
    assert rate_limit.redis_client.ttl("ratelimit:stale-test") == -1
    rate_limit.hit("stale-test", 10, 30)
    assert 0 < rate_limit.redis_client.ttl("ratelimit:stale-test") <= 30
    rate_limit.reset("stale-test")
