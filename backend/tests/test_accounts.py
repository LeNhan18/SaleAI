import hashlib
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import BoundedSemaphore, Event
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlmodel import Session, select

from saleai.config import settings
from saleai.schemas.account import AccountProfileInput, PurchaseUpdate
from saleai.schemas.shop import Profile, ShoppingIntent
from saleai.services import accounts, profiles

PASSWORD = "a secure account password"


@pytest.fixture
def service(tmp_path, monkeypatch):
    def quick_scrypt(value, *, salt, n, r, p, dklen, maxmem):
        assert (n, r, p, dklen, maxmem) == (32768, 8, 3, 32, 64 * 1024 * 1024)
        return hashlib.sha256(salt + value).digest()

    monkeypatch.setattr(accounts.hashlib, "scrypt", quick_scrypt)
    engine = profiles.initialize(tmp_path / "accounts.sqlite3")
    config = replace(settings, auth_cookie_secure=False, auth_attempts_per_ip=1000,
                     auth_attempts_per_username=1000)
    yield accounts.AccountService(engine, config)
    engine.dispose()


def user(service, username="first.user"):
    view, raw = service.register(username, PASSWORD, "test-ip")
    return view.user.id, raw


def test_real_scrypt_password_hash_matches_without_storing_plaintext():
    encoded = accounts.password_hash(PASSWORD)
    assert encoded.startswith("scrypt$32768$8$3$")
    assert PASSWORD not in encoded
    assert accounts.password_matches(PASSWORD, encoded)
    assert not accounts.password_matches("a different secure password", encoded)


def test_passwords_have_independent_salts_and_sessions_only_store_hashes(service):
    first, token = user(service)
    second, _ = user(service, "second.user")
    identity = service.resolve_session(token)
    assert identity.user_id == first and token not in repr(identity)
    with Session(service.engine) as session:
        users = session.exec(select(accounts.UserRecord)).all()
        sessions = session.exec(select(accounts.SessionRecord)).all()
        assert len({row.password_hash for row in users}) == 2
        assert all(row.password_hash != PASSWORD for row in users)
        assert all(len(row.token_hash) == 64 and row.token_hash != token for row in sessions)
        assert {row.id for row in users} == {first, second}


def test_session_expiry_revoke_and_rotation(service, monkeypatch):
    identifier, old = user(service)
    _, current = service.login("FIRST.USER", PASSWORD, "test-ip", prior_token=old)
    assert current != old and service.resolve_session(old) is None
    identity = service.resolve_session(current)
    assert identity.user_id == identifier
    assert identity.csrf_token == service.session_view(identity).csrf_token
    original = accounts.now()
    monkeypatch.setattr(accounts, "now", lambda: original + timedelta(days=8))
    assert service.resolve_session(current) is None
    monkeypatch.setattr(accounts, "now", lambda: original)
    service.revoke(identity)
    assert service.resolve_session(current) is None


def test_failed_login_keeps_previous_session(service):
    _, token = user(service)
    with pytest.raises(HTTPException) as exc:
        service.login("first.user", "a wrong account password", "test-ip", prior_token=token)
    assert exc.value.status_code == 401
    assert service.resolve_session(token) is not None


def test_kdf_concurrency_is_bounded_before_entering_scrypt(monkeypatch):
    entered, release = Event(), Event()
    calls = []
    monkeypatch.setattr(accounts, "_kdf_slots", BoundedSemaphore(2))

    def slow(*args, **kwargs):
        calls.append(True)
        if len(calls) == 2:
            entered.set()
        assert release.wait(3)
        return b"x" * 32

    monkeypatch.setattr(accounts.hashlib, "scrypt", slow)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(accounts._derive, PASSWORD, b"x" * 16) for _ in range(2)]
        try:
            assert entered.wait(3)
            with pytest.raises(HTTPException) as exc:
                accounts._derive(PASSWORD, b"x" * 16)
            assert exc.value.status_code == 429 and len(calls) == 2
        finally:
            release.set()
        assert all(job.result(timeout=3) == b"x" * 32 for job in pending)
    assert accounts._derive(PASSWORD, b"x" * 16) == b"x" * 32


def test_ip_and_username_throttles_run_before_hashing(service, monkeypatch):
    service.config = replace(service.config, auth_attempts_per_ip=2, auth_attempts_per_username=2)
    calls = []
    monkeypatch.setattr(accounts, "password_matches", lambda *args: calls.append(True) or False)
    for name in ["unknown.one", "unknown.two"]:
        with pytest.raises(HTTPException) as exc:
            service.login(name, PASSWORD, "same-ip")
        assert exc.value.status_code == 401
    with pytest.raises(HTTPException) as exc:
        service.login("unknown.three", PASSWORD, "same-ip")
    assert exc.value.status_code == 429 and len(calls) == 2
    for ip in ["other-ip-1", "other-ip-2"]:
        with pytest.raises(HTTPException):
            service.login("shared.name", PASSWORD, ip)
    with pytest.raises(HTTPException) as exc:
        service.login("SHARED.NAME", PASSWORD, "other-ip-3")
    assert exc.value.status_code == 429 and len(calls) == 4


def test_account_profile_is_separate_even_when_guest_uuid_matches_owner(service):
    identifier, _ = user(service)
    guest = profiles.put(service.engine, Profile(anon_id=identifier, measurements={"chest_cm": 80}))
    assert service.get_profile(identifier).updated_at is None
    assert service.get_profile_as_shop(identifier) is None
    saved = service.put_profile(identifier, AccountProfileInput(measurements={"chest_cm": 100}, region="TP.HCM"))
    assert saved.measurements.chest_cm == 100
    assert service.get_profile_as_shop(identifier).measurements.chest_cm == 100
    assert "anon_id" not in saved.model_dump()
    assert profiles.get(service.engine, identifier) == guest
    service.delete_profile(identifier)
    assert service.get_profile_as_shop(identifier) is None
    assert profiles.get(service.engine, identifier) == guest


def test_history_idempotency_scope_and_mismatch_are_atomic(service):
    first, _ = user(service)
    second, _ = user(service, "second.user")
    key, intent = str(uuid4()), ShoppingIntent(category="ao_thun", budget_max_vnd=100000)
    initial = service.record_search(first, intent, key)
    assert service.record_search(first, intent, key).id == initial.id
    assert service.record_search(second, intent, key).id != initial.id
    with pytest.raises(HTTPException) as exc:
        service.record_search(first, ShoppingIntent(category="quan_jean"), key)
    assert exc.value.status_code == 409
    assert len(service.search_history(first).items) == 1
    with pytest.raises(HTTPException) as exc:
        service.record_search(first, intent, "not-a-uuid")
    assert exc.value.status_code == 422


def test_parallel_same_key_writes_one_row(service):
    identifier, _ = user(service)
    key, intent = str(uuid4()), ShoppingIntent(category="ao_thun")
    with ThreadPoolExecutor(max_workers=4) as pool:
        values = list(pool.map(lambda _: service.record_search(identifier, intent, key).id, range(4)))
    assert len(set(values)) == 1
    assert len(service.search_history(identifier).items) == 1


def test_cursors_are_scoped_to_user_and_history_kind_and_pagination_has_no_duplicates(service):
    first, _ = user(service)
    second, _ = user(service, "second.user")
    identifiers = {service.record_search(first, ShoppingIntent(category="ao_thun")).id for _ in range(5)}
    page = service.search_history(first, limit=2)
    assert len(page.items) == 2 and page.next_cursor is not None
    for owner, getter in [(second, service.search_history), (first, service.purchases)]:
        with pytest.raises(HTTPException) as exc:
            getter(owner, cursor=page.next_cursor)
        assert exc.value.status_code == 422
    collected = {item.id for item in page.items}
    while page.next_cursor is not None:
        page = service.search_history(first, limit=2, cursor=page.next_cursor)
        assert not collected.intersection(item.id for item in page.items)
        collected.update(item.id for item in page.items)
    assert collected == identifiers
    assert service.search_history(second).items == []


def test_each_history_retains_at_most_200_minimal_records(service):
    owner, _ = user(service)
    intent = ShoppingIntent(category="ao_thun", keywords=["công sở"])
    for _ in range(203):
        service.record_search(owner, intent, str(uuid4()))
        service.record_prepared(owner, "offer-reference", "shop-reference", "woocommerce", "L", intent, str(uuid4()))
    with Session(service.engine) as session:
        searches = session.exec(select(accounts.SearchRecord)).all()
        purchases = session.exec(select(accounts.PurchaseRecord)).all()
        keys = session.exec(select(accounts.IdempotencyRecord)).all()
        assert len(searches) == len(purchases) == 200 and len(keys) == 400
        assert set(accounts.PurchaseRecord.model_fields) == {
            "id", "user_id", "created_at", "updated_at", "offer_id", "shop_id", "source", "selected_size",
            "state", "intent_json", "paid_vnd",
        }
        assert all(ShoppingIntent.model_validate_json(row.intent_json) == intent for row in searches + purchases)


def test_purchase_idor_rejected_and_manual_paid_never_debits_balance(service):
    first, _ = user(service)
    second, _ = user(service, "second.user")
    service.put_balance(first, 500000)
    item = service.record_prepared(first, "offer", "shop", "woocommerce", "M", ShoppingIntent())
    for action in [lambda: service.update_purchase(second, item.id, PurchaseUpdate(state="self_reported_purchased")),
                   lambda: service.delete_purchase(second, item.id)]:
        with pytest.raises(HTTPException) as exc:
            action()
        assert exc.value.status_code == 404
    changed = service.update_purchase(first, item.id, PurchaseUpdate(state="self_reported_purchased", paid_vnd=200000))
    assert changed.paid_vnd == 200000 and changed.state == "self_reported_purchased"
    assert service.get_balance(first).balance_vnd == 500000
    assert service.purchases(second).items == []


def test_deleting_account_revokes_all_sessions_and_blocks_late_history_writes(service):
    owner, token = user(service)
    _, second_token = service.login("first.user", PASSWORD, "test-ip")
    service.put_profile(owner, AccountProfileInput(measurements={"waist_cm": 70}))
    service.put_balance(owner, 123)
    service.record_search(owner, ShoppingIntent(), str(uuid4()))
    service.record_prepared(owner, "offer", "shop", "mock_catalog", None, ShoppingIntent(), str(uuid4()))
    with pytest.raises(HTTPException) as exc:
        service.delete_account(owner, "not the correct password", "test-ip")
    assert exc.value.status_code == 401 and service.resolve_session(token)
    service.delete_account(owner, PASSWORD, "test-ip")
    assert service.resolve_session(token) is None and service.resolve_session(second_token) is None
    for action in [lambda: service.record_search(owner, ShoppingIntent()),
                   lambda: service.put_profile(owner, AccountProfileInput()),
                   lambda: service.record_prepared(owner, "offer", "shop", "mock_catalog", None, ShoppingIntent())]:
        with pytest.raises(HTTPException) as exc:
            action()
        assert exc.value.status_code == 401
    with Session(service.engine) as session:
        for model in [accounts.UserRecord, accounts.SessionRecord, accounts.AccountProfileRecord,
                      accounts.BalanceRecord, accounts.SearchRecord, accounts.PurchaseRecord,
                      accounts.IdempotencyRecord]:
            assert session.exec(select(model)).all() == []


@pytest.mark.parametrize("configured,secure", [("0", False), ("1", True), ("true", True), ("typo", True), ("", True)])
def test_cookie_secure_is_only_disabled_by_explicit_local_zero(configured, secure):
    result = subprocess.run(
        [sys.executable, "-c", "from saleai.config import settings; print(int(settings.auth_cookie_secure))"],
        capture_output=True, text=True, timeout=10, check=True,
        env={**os.environ, "AUTH_COOKIE_SECURE": configured},
    )
    assert result.stdout.strip() == str(int(secure))


def test_expired_session_cannot_write_history_after_owner_resolution(service, monkeypatch):
    owner, token = user(service)
    assert service.resolve_session(token).user_id == owner
    expired = accounts.now() + timedelta(days=8)
    monkeypatch.setattr(accounts, "now", lambda: expired)
    for action in [lambda: service.record_search(owner, ShoppingIntent(), session_token=token),
                   lambda: service.record_prepared(owner, "offer", "shop", "mock_catalog", None,
                                                    ShoppingIntent(), session_token=token)]:
        with pytest.raises(HTTPException) as exc:
            action()
        assert exc.value.status_code == 401
    assert service.search_history(owner).items == []
    assert service.purchases(owner).items == []


def test_history_payload_limit_counts_utf8_bytes_before_any_database_write(service):
    owner, _ = user(service)
    intent = ShoppingIntent(keywords=["á" * 4200])
    for action in [lambda: service.record_search(owner, intent),
                   lambda: service.record_prepared(owner, "offer", "shop", "woocommerce", None, intent)]:
        with pytest.raises(HTTPException) as exc:
            action()
        assert exc.value.status_code == 422
    assert service.search_history(owner).items == []
    assert service.purchases(owner).items == []
