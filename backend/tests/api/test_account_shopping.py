"""Tài khoản, khách và cache mua sắm phải giữ chủ thể tách biệt."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app
from saleai.routers import shop as shop_router
from saleai.services import accounts, summary

ORIGIN = "http://localhost:3000"
PASSWORD = "safe account shopping password"
ANON = "c0ffee00-1234-4567-8910-abcdef123456"
INTENT = {"category": "ao_so_mi", "color": "xanh_nhat", "budget_max_vnd": 500000}


@pytest.fixture
def browser(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "_derive", lambda password, salt: hashlib.sha256(salt + password.encode()).digest())
    config = replace(settings, db_path=tmp_path / "shopping-accounts.sqlite3", auth_cookie_secure=False,
                     rate_limit_per_minute=1000, auth_attempts_per_ip=1000, auth_attempts_per_username=1000)
    with TestClient(create_app(config)) as client:
        yield client


def register(client, username):
    client.cookies.clear()
    response = client.post("/auth/register", json={"username": username, "password": PASSWORD},
                           headers={"Origin": ORIGIN, "X-SaleAI-Client": "web"})
    assert response.status_code == 201
    session = response.json()
    return session["user"]["id"], {
        "Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"],
        "Cookie": "saleai_session=" + response.cookies["saleai_session"],
    }


def save_profile(client, headers, chest=92):
    result = client.put("/account/profile", headers=headers, json={
        "measurements": {"chest_cm": chest, "height_cm": 172, "weight_kg": 65},
        "fit_pref": "regular", "default_budget_vnd": 500000,
    })
    assert result.status_code == 200


def test_account_profile_is_authoritative_and_never_guest_uuid_claim(browser):
    first, first_headers = register(browser, "first.user")
    save_profile(browser, first_headers)
    browser.cookies.clear()
    # The public guest UUID may equal a known account ID without granting account access.
    assert browser.get("/shop/profile", params={"anon_id": first}).status_code == 404
    assert browser.put("/shop/profile", json={
        "anon_id": first, "measurements": {"chest_cm": 140},
    }).status_code == 200
    result = browser.post("/shop/search", json={"anon_id": first, "intent": INTENT}, headers=first_headers)
    assert result.status_code == 200
    assert result.json()["profile_used"] == "self"
    assert any(row["recommended_size"] is not None for row in result.json()["results"])
    _, second_headers = register(browser, "second.user")
    other = browser.post("/shop/search", json={"anon_id": first, "intent": INTENT}, headers=second_headers)
    assert other.status_code == 200 and other.json()["profile_used"] == "none"
    assert all(row["recommended_size"] is None for row in other.json()["results"])
    empty = browser.get("/account/profile", headers=second_headers).json()
    assert empty["measurements"]["chest_cm"] is None
    assert browser.get("/shop/profile", params={"anon_id": ANON}, headers=first_headers).status_code == 403


def test_search_history_uses_normalized_account_intent_and_deduplicates(browser):
    _, headers = register(browser, "history.user")
    save_profile(browser, headers)
    key = str(uuid4())
    body = {"anon_id": ANON, "intent": {"category": "ao_so_mi", "color": "xanh_nhat"}}
    for _ in range(2):
        response = browser.post("/shop/search", json=body, headers={**headers, "Idempotency-Key": key})
        assert response.status_code == 200
    page = browser.get("/account/search-history", headers=headers).json()
    assert len(page["items"]) == 1
    assert page["items"][0]["intent"]["budget_max_vnd"] == 500000
    raw = browser.get("/account/search-history", headers=headers).text
    assert all(word not in raw for word in ("measurements", "chest_cm", "transcript", "image_url", "title"))
    assert browser.post("/shop/search", json={"intent": {"category": "tui_xach"}},
                        headers={**headers, "Idempotency-Key": key}).status_code == 409


def test_temporary_profile_is_not_saved_to_account_or_search_history(browser):
    _, headers = register(browser, "temporary.user")
    save_profile(browser, headers)
    result = browser.post("/shop/search", headers=headers, json={
        "anon_id": ANON, "intent": {**INTENT, "profile_mode": "temp"},
        "temp_profile": {"anon_id": ANON, "measurements": {"chest_cm": 110, "weight_kg": 80}},
    })
    assert result.status_code == 200 and result.json()["profile_used"] == "temp"
    assert browser.get("/account/profile", headers=headers).json()["measurements"]["chest_cm"] == 92
    history = browser.get("/account/search-history", headers=headers).text
    assert "chest_cm" not in history and "weight_kg" not in history


def test_purchase_history_is_private_self_reported_and_never_debits_balance(browser):
    _, first_headers = register(browser, "buyer.first")
    save_profile(browser, first_headers)
    assert browser.put("/account/balance", json={"balance_vnd": 1000000}, headers=first_headers).status_code == 200
    response = browser.post("/shop/search", json={"intent": INTENT}, headers=first_headers)
    assert response.status_code == 200
    result = response.json()["results"][0]
    body = {"intent": response.json()["intent"], "offer_id": result["offer"]["offer_id"]}
    key = str(uuid4())
    for _ in range(2):
        prepared = browser.post("/shop/order/prepare", json=body,
                                headers={**first_headers, "Idempotency-Key": key})
        assert prepared.status_code == 200 and prepared.json()["simulated"]
    history = browser.get("/account/purchases", headers=first_headers).json()["items"]
    assert len(history) == 1 and history[0]["state"] == "prepared"
    assert all(word not in history[0] for word in ("title", "price_vnd", "image_url", "shop_name"))
    identifier = history[0]["id"]
    _, second_headers = register(browser, "buyer.second")
    assert browser.get("/account/purchases", headers=second_headers).json()["items"] == []
    assert browser.patch(f"/account/purchases/{identifier}", headers=second_headers,
                         json={"state": "self_reported_purchased"}).status_code == 404
    assert browser.delete(f"/account/purchases/{identifier}", headers=second_headers).status_code == 404
    marked = browser.patch(f"/account/purchases/{identifier}", headers=first_headers,
                           json={"state": "self_reported_purchased", "paid_vnd": 409000})
    assert marked.status_code == 200 and marked.json()["state"] == "self_reported_purchased"
    assert browser.get("/account/balance", headers=first_headers).json()["balance_vnd"] == 1000000


def test_all_authenticated_shopping_posts_require_csrf_and_private_responses_not_cached(browser):
    _, headers = register(browser, "csrf.shopping")
    without = {k: v for k, v in headers.items() if k != "X-CSRF-Token"}
    for path, body in [("/shop/intent", {"text": "tìm áo sơ mi"}),
                       ("/shop/search", {"intent": INTENT}),
                       ("/shop/offers/gio-oxford-xanhnhat/recheck", {"intent": INTENT}),
                       ("/shop/order/prepare", {"intent": INTENT, "offer_id": "gio-oxford-xanhnhat"})]:
        denied = browser.post(path, json=body, headers=without)
        assert denied.status_code == 403 and denied.headers["cache-control"] == "no-store"
    malformed = browser.put("/account/profile", json={"user_id": "forged"}, headers=headers)
    assert malformed.status_code == 422 and malformed.headers["cache-control"] == "no-store"
    assert "cookie" in malformed.headers["vary"].lower()


def test_unavailable_shop_cannot_reveal_another_accounts_snapshot(browser, monkeypatch):
    first, headers = register(browser, "snapshot.owner")
    save_profile(browser, headers)
    response = browser.post("/shop/search", json={"intent": INTENT}, headers=headers)
    assert response.status_code == 200
    offer_id = response.json()["results"][0]["offer"]["offer_id"]
    _, other = register(browser, "snapshot.other")

    def unavailable(*_):
        raise RuntimeError("synthetic unavailable catalog")

    monkeypatch.setattr(browser.app.state.shop.adapter, "list_offers", unavailable)
    body = {"anon_id": first, "intent": INTENT}
    own = browser.post(f"/shop/offers/{offer_id}/recheck", json=body, headers=headers)
    assert own.status_code == 200 and own.json()["result"] is not None
    wrong = browser.post(f"/shop/offers/{offer_id}/recheck", json=body, headers=other)
    assert wrong.status_code == 200 and wrong.json()["result"] is None
    guest = browser.post(f"/shop/offers/{offer_id}/recheck", json=body, headers={"Cookie": ""})
    assert guest.status_code == 200 and guest.json()["result"] is None


def test_logout_during_inflight_search_does_not_restore_private_cache_or_history(browser, monkeypatch):
    _, headers = register(browser, "inflight.owner")
    save_profile(browser, headers)
    began, release = Event(), Event()
    original = summary.generate

    def wait_summary(*args, **kwargs):
        if not began.is_set():
            began.set()
            assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(summary, "generate", wait_summary)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(browser.post, "/shop/search", json={"intent": INTENT}, headers=headers)
        try:
            assert began.wait(3)
            assert browser.post("/auth/logout", json={}, headers=headers).status_code == 200
        finally:
            release.set()
        result = pending.result(timeout=5)
        assert result.status_code == 401
    assert not browser.app.state.shop._snapshots


@pytest.mark.parametrize("change", ["logout", "profile"])
@pytest.mark.parametrize("path", ["/shop/search", "/shop/offers/gio-oxford-xanhnhat/recheck", "/shop/order/prepare"])
def test_context_epoch_survives_gap_before_service_entry(browser, monkeypatch, change, path):
    identifier, headers = register(browser, "context.owner")
    save_profile(browser, headers)
    began, release = Event(), Event()
    original = shop_router.shopping_context

    def paused_context(request):
        resolved = original(request)
        if not began.is_set():
            began.set()
            assert release.wait(5)
        return resolved

    monkeypatch.setattr(shop_router, "shopping_context", paused_context)
    body = {"intent": INTENT}
    if path == "/shop/order/prepare":
        body["offer_id"] = "gio-oxford-xanhnhat"
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(browser.post, path, json=body, headers=headers)
        try:
            assert began.wait(3)
            if change == "logout":
                assert browser.post("/auth/logout", json={}, headers=headers).status_code == 200
            else:
                save_profile(browser, headers, chest=105)
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 409
    assert not browser.app.state.shop._snapshots
    assert f"account:{identifier}" not in browser.app.state.shop._epochs
