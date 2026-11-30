from dataclasses import replace
from time import sleep

import pytest
from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app
from tests.core.test_rank import fixture


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(replace(settings, db_path=tmp_path / "profile.sqlite3", demo_mode=True))) as client:
        yield client


def setup_search(client, name="search_lightblue"):
    profile = fixture("profile")
    assert client.put("/shop/profile", json=profile).status_code == 200
    request = {"intent": fixture(name)["intent"], "anon_id": profile["anon_id"]}
    response = client.post("/shop/search", json=request)
    assert response.status_code == 200
    return request, response.json()


def comparable(value):
    if isinstance(value, dict):
        return {k: comparable(v) for k, v in value.items() if k not in {"message", "summary", "reasons", "checked_at"}}
    if isinstance(value, list):
        return [comparable(v) for v in value]
    return value


def test_search_and_rechecks_match_fixtures(client):
    for name in ["search_white", "search_lightblue"]:
        request, result = setup_search(client, name)
        assert comparable(result) == comparable(fixture(name))
    url = "/shop/offers/gio-oxford-xanhnhat/recheck"
    request["size"] = "L"
    response = client.post(url, json=request)
    assert comparable(response.json()) == comparable(fixture("recheck_unchanged"))
    assert (
        client.post("/shop/demo/drift", json={"offer_id": "gio-oxford-xanhnhat", "price_vnd": 419000}).status_code
        == 200
    )
    assert comparable(client.post(url, json=request).json()) == comparable(fixture("recheck_changed"))
    assert client.post(
        "/shop/demo/drift", json={"offer_id": "gio-oxford-xanhnhat", "stock_by_size": {"L": 0}}
    ).is_success
    result = client.post(url, json=request).json()
    assert result["status"] == "no_longer_fits"
    assert {"field": "stock_by_size.L", "before": 3, "after": 0} in result["changes"]
    assert client.post("/shop/demo/drift", json={"reset": True}).is_success
    assert client.post(url, json=request).json()["result"]["total_vnd"] == 429000


def test_profile_persistence_isolation_temp_and_delete(client, tmp_path):
    request, _ = setup_search(client)
    anon = request["anon_id"]
    assert client.get("/shop/profile", params={"anon_id": "somebody-else"}).status_code == 404
    assert client.get("/shop/profile", params={"anon_id": "' OR 1=1 --"}).status_code == 404
    assert client.get("/shop/profile", params={"anon_id": anon}).json()["measurements"]["chest_cm"] == 92
    with TestClient(create_app(replace(settings, db_path=tmp_path / "profile.sqlite3"))) as second:
        assert second.get("/shop/profile", params={"anon_id": anon}).status_code == 200
    request["intent"]["profile_mode"] = "temp"
    request["temp_profile"] = {**fixture("profile"), "measurements": {"chest_cm": 110}}
    response = client.post("/shop/search", json=request).json()
    assert response["profile_used"] == "temp"
    assert client.get("/shop/profile", params={"anon_id": anon}).json()["measurements"]["chest_cm"] == 92
    request["temp_profile"] = None
    assert client.post("/shop/search", json=request).json()["profile_used"] == "none"
    assert client.delete("/shop/profile", params={"anon_id": anon}).json() == {"deleted": True}
    assert client.get("/shop/profile", params={"anon_id": anon}).status_code == 404
    assert not client.app.state.shop._snapshots


def test_recheck_timeout_stale_and_no_snapshot(client, monkeypatch):
    request, _ = setup_search(client)
    request["size"] = "L"
    shop = client.app.state.shop
    shop.timeout = 0.01

    def slow(*args):
        sleep(0.03)
        raise RuntimeError("adapter unavailable")

    monkeypatch.setattr(shop.adapter, "get_offer", slow)
    result = client.post("/shop/offers/gio-oxford-xanhnhat/recheck", json=request).json()
    assert result["status"] == "unavailable"
    assert not result["result"]["all_pass"]
    assert result["open_url"] == ""
    assert all(c["status"] == "unverified" for c in result["result"]["checks"] if c["name"] != "color")
    request["anon_id"] = "unrelated-anon"
    assert client.post("/shop/offers/gio-oxford-xanhnhat/recheck", json=request).json()["result"] is None


def test_unresolved_deadline_does_not_claim_pass(client):
    request, _ = setup_search(client)
    request["intent"]["deadline"] = {"kind": "weekday"}
    response = client.post("/shop/search", json=request)
    assert response.is_success
    for result in response.json()["results"]:
        assert next(c for c in result["checks"] if c["name"] == "delivery")["status"] == "unverified"


def test_recheck_small_size_missing_offer_bad_inputs_and_demo_gate(client, tmp_path):
    request, _ = setup_search(client)
    request["size"] = "M"
    assert client.post("/shop/offers/gio-oxford-xanhnhat/recheck", json=request).json()["status"] == "no_longer_fits"
    assert client.post("/shop/offers/unknown/recheck", json=request).status_code == 404
    assert client.post("/shop/demo/drift", json={"offer_id": "unknown", "price_vnd": 0}).status_code == 404
    assert (
        client.post(
            "/shop/demo/drift", json={"offer_id": "gio-oxford-xanhnhat", "stock_by_size": {"L": -1}}
        ).status_code
        == 422
    )
    invalid = client.post("/shop/search", json={"intent": {"budget_max_vnd": -1}})
    assert invalid.status_code == 422 and isinstance(invalid.json()["detail"], str)
    with TestClient(create_app(replace(settings, db_path=tmp_path / "disabled.sqlite3", demo_mode=False))) as disabled:
        assert disabled.post("/shop/demo/drift", json={"reset": True}).status_code == 404
