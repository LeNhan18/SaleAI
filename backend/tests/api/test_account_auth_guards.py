"""Kiểm tra biên cookie, Origin, CSRF và quyền sở hữu ở HTTP thật của TestClient."""

import hashlib
import os
import sqlite3
import stat
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app
from saleai.schemas.shop import Profile
from saleai.services import accounts, profiles

ORIGIN = "http://localhost:3000"
PASSWORD = "private account test password"
JSON_CLIENT = {"Origin": ORIGIN, "X-SaleAI-Client": "web"}


@pytest.fixture
def app_client(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "_derive", lambda password, salt: hashlib.sha256(salt + password.encode()).digest())
    config = replace(settings, db_path=tmp_path / "auth-http.sqlite3", auth_cookie_secure=False,
                     auth_attempts_per_ip=1000, auth_attempts_per_username=1000)
    with TestClient(create_app(config)) as client:
        yield client


def sign_up(client):
    response = client.post("/auth/register", json={"username": "private.user", "password": PASSWORD},
                           headers=JSON_CLIENT)
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example", "http://localhost:3001",
                                   "http://localhost:3000.evil.example"])
@pytest.mark.parametrize("path", ["/auth/register", "/auth/login"])
def test_login_origin_rejected_before_password_hash(app_client, monkeypatch, origin, path):
    calls = []
    monkeypatch.setattr(accounts, "_derive", lambda *_: calls.append(True))
    headers = {"X-SaleAI-Client": "web"}
    if origin is not None:
        headers["Origin"] = origin
    response = app_client.post(path, json={"username": "private.user", "password": PASSWORD}, headers=headers)
    assert response.status_code == 403 and not calls
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/auth/register", "/auth/login"])
def test_login_requires_custom_header_and_json(app_client, monkeypatch, path):
    calls = []
    monkeypatch.setattr(accounts, "_derive", lambda *_: calls.append(True))
    body = {"username": "private.user", "password": PASSWORD}
    assert app_client.post(path, json=body, headers={"Origin": ORIGIN}).status_code == 403
    assert app_client.post(path, data=body, headers=JSON_CLIENT).status_code in {415, 422}
    assert not calls


def test_production_cookie_flags_rotation_and_logout_revoke(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "_derive", lambda password, salt: hashlib.sha256(salt + password.encode()).digest())
    config = replace(settings, db_path=tmp_path / "secure.sqlite3", auth_cookie_secure=True)
    with TestClient(create_app(config), base_url="https://testserver") as client:
        session = sign_up(client)
        old = client.cookies["__Host-saleai_session"]
        assert old not in str(session)
        response = client.post("/auth/login", json={"username": "private.user", "password": PASSWORD},
                               headers=JSON_CLIENT)
        assert response.status_code == 200
        header = response.headers["set-cookie"].lower()
        assert all(flag in header for flag in ("secure", "httponly", "samesite=lax", "path=/"))
        assert "domain=" not in header
        assert client.cookies["__Host-saleai_session"] != old
        assert client.app.state.accounts.resolve_session(old) is None
        token = client.cookies["__Host-saleai_session"]
        csrf = response.json()["csrf_token"]
        assert client.post("/auth/logout", json={}, headers={**JSON_CLIENT, "X-CSRF-Token": csrf}).status_code == 200
        assert client.app.state.accounts.resolve_session(token) is None
        assert client.get("/account/balance").status_code == 401


@pytest.mark.parametrize("token", [None, "invalid", "a" * 64, "é" * 64])
def test_account_mutation_rejects_invalid_csrf_without_saving(app_client, token):
    sign_up(app_client)
    headers = {"Origin": ORIGIN}
    if token is not None:
        headers["X-CSRF-Token"] = token
    # Raw ASGI permits a Latin-1 header to exercise the Unicode comparison guard.
    if token == "é" * 64:
        headers["X-CSRF-Token"] = token.encode("utf-8").decode("latin-1")
        response = app_client.put("/account/balance", json={"balance_vnd": 123},
                                  headers=[(key.encode(), value.encode("latin-1")) for key, value in headers.items()])
    else:
        response = app_client.put("/account/balance", json={"balance_vnd": 123}, headers=headers)
    assert response.status_code == 403 and response.headers["cache-control"] == "no-store"
    assert app_client.get("/account/balance").json()["balance_vnd"] is None


def test_me_clears_expired_or_tampered_cookie_and_never_caches(app_client):
    assert app_client.get("/auth/me").json() == {"user": None, "csrf_token": None}
    app_client.cookies.set("saleai_session", "not-a-session", domain="testserver.local", path="/")
    response = app_client.get("/auth/me")
    assert response.status_code == 200 and response.json()["user"] is None
    assert response.headers["cache-control"] == "no-store"
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_profile_delete_and_account_delete_do_not_leak_data(app_client):
    session = sign_up(app_client)
    headers = {"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]}
    assert app_client.put("/account/profile", json={"measurements": {"height_cm": 172, "weight_kg": 65}},
                          headers=headers).status_code == 200
    assert app_client.delete("/account/profile", headers=headers).status_code == 200
    assert app_client.get("/account/profile").json()["measurements"]["height_cm"] is None
    assert app_client.request("DELETE", "/account", json={"password": "wrong but long test password"},
                              headers=headers).status_code == 401
    assert app_client.get("/auth/me").json()["user"]["id"] == session["user"]["id"]
    assert app_client.request("DELETE", "/account", json={"password": PASSWORD}, headers=headers).status_code == 200
    assert app_client.get("/auth/me").json()["user"] is None
    assert app_client.get("/account/profile").status_code == 401


def test_existing_guest_database_migrates_without_claiming_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "_derive", lambda password, salt: hashlib.sha256(salt + password.encode()).digest())
    path = tmp_path / "existing.sqlite3"
    anon = "c0ffee00-1234-4567-8910-abcdef123456"
    old = Profile(anon_id=anon, measurements={"height_cm": 170, "weight_kg": 60})
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE profilerecord (anon_id VARCHAR NOT NULL PRIMARY KEY, payload VARCHAR NOT NULL)",
        )
        connection.execute("INSERT INTO profilerecord VALUES (?, ?)", (anon, old.model_dump_json()))
    config = replace(settings, db_path=path, auth_cookie_secure=False)
    with TestClient(create_app(config)) as client:
        assert client.get("/shop/profile", params={"anon_id": anon}).json()["measurements"]["height_cm"] == 170
        sign_up(client)
        assert client.get("/account/profile").json()["measurements"]["height_cm"] is None
        with sqlite3.connect(path) as connection:
            assert connection.execute("SELECT payload FROM profilerecord WHERE anon_id=?", (anon,)).fetchone()[0]


@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
def test_existing_private_database_permissions_are_restricted(tmp_path):
    path = tmp_path / "private.sqlite3"
    path.touch(mode=0o644)
    path.chmod(0o644)
    engine = profiles.initialize(path)
    try:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    finally:
        engine.dispose()
