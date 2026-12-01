from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app

BODY = {"offer_id": "gio-oxford-xanhnhat", "size": "L", "budget_max_vnd": 500000}
COMPARE = {"offer_ids": [BODY["offer_id"], "pho-congso-trang"], "size": "L", "priority": "total"}


def test_compare_uses_fresh_catalog_with_shipping_and_discounts(client):
    response = client.post("/demo-store/api/compare", json=COMPARE)
    assert response.status_code == 200
    result = response.json()
    assert [item["offer_id"] for item in result["items"]] == COMPARE["offer_ids"]
    assert result["verdict"]["preferred_offer_ids"] == [BODY["offer_id"]]
    assert result["items"][0]["total_vnd"] == 409000
    client.post("/shop/demo/drift", json={"offer_id": BODY["offer_id"], "price_vnd": 550000})
    updated = client.post("/demo-store/api/compare", json=COMPARE).json()
    assert updated["items"][0]["total_vnd"] == 560000
    assert updated["verdict"]["preferred_offer_ids"] == ["pho-congso-trang"]


def test_compare_trust_uses_entire_catalog_and_stays_visible_at_checkout(client):
    suspicious = "nghi-van-01-den"
    body = {**COMPARE, "offer_ids": [BODY["offer_id"], suspicious]}
    result = client.post("/demo-store/api/compare", json=body).json()
    assert result["items"][1]["trust"]["reason"] == "price_anomaly"
    assert result["verdict"]["preferred_offer_ids"] == []
    quote = client.post("/demo-store/api/quote", json={**BODY, "offer_id": suspicious}).json()
    assert any(c["reason"] == "price_anomaly" for c in quote["checks"])


@pytest.mark.parametrize("overrides,status", [
    ({"offer_ids": [BODY["offer_id"]]}, 422), ({"offer_ids": list("abcd")}, 422),
    ({"offer_ids": [BODY["offer_id"]] * 2}, 422), ({"offer_ids": [BODY["offer_id"], True]}, 422),
    ({"offer_ids": [BODY["offer_id"], "missing"]}, 404), ({"size": "UNKNOWN"}, 422),
    ({"priority": "rating"}, 422), ({"prices": [1, 2]}, 422),
])
def test_compare_rejects_invalid_selections(client, overrides, status):
    assert client.post("/demo-store/api/compare", json={**COMPARE, **overrides}).status_code == status


def test_page_catalog_and_confirmation_share_saleai_catalog(client):
    assert client.get("/demo-store/").status_code == 200
    for path in ["app.js", "style.css"]:
        assert client.get("/demo-store/" + path).status_code == 200
    response = client.get("/demo-store/api/catalog").json()
    assert response["simulated"] is True
    assert all("(HƯ CẤU)" in row["shop_name"] for row in response["products"])
    quote = client.post("/demo-store/api/quote", json=BODY).json()
    assert quote["total_vnd"] == 409000
    before = client.app.state.shop.adapter.get_offer(BODY["offer_id"], settings.today)
    result = client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 409000})
    assert result.status_code == 200
    assert result.json()["simulated"] is True
    assert result.json()["order_id"].startswith("DEMO-")
    after = client.app.state.shop.adapter.get_offer(BODY["offer_id"], settings.today)
    assert before.stock_by_size == after.stock_by_size


def test_confirmation_rechecks_price_and_stock(client):
    client.post("/shop/demo/drift", json={"offer_id": BODY["offer_id"], "price_vnd": 419000})
    assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 409000}).status_code == 409
    quote = client.post("/demo-store/api/quote", json=BODY).json()
    assert quote["total_vnd"] == 429000
    client.post("/shop/demo/drift", json={"offer_id": BODY["offer_id"], "stock_by_size": {"L": 0}})
    assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 429000}).status_code == 409


@pytest.mark.parametrize("updates", [{"shipping_fee_vnd": None}, {"stock_by_size": None}])
def test_api_blocks_confirmation_when_data_is_missing(client, monkeypatch, updates):
    adapter = client.app.state.shop.adapter
    original = adapter.get_offer(BODY["offer_id"], settings.today)
    monkeypatch.setattr(adapter, "list_offers", lambda day: [original.model_copy(update=updates)])
    response = client.post("/demo-store/api/quote", json=BODY)
    assert response.status_code == 200
    assert response.json()["can_confirm"] is False
    assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 409000}).status_code == 409


def test_unknown_product_and_untrusted_confirmation(client):
    assert client.post("/demo-store/api/quote", json={**BODY, "offer_id": "missing"}).status_code == 404
    for value in [True, "409000", -1]:
        response = client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": value})
        assert response.status_code == 422
    assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 1}).status_code == 409


@pytest.mark.parametrize("body", [
    {**BODY, "size": "UNKNOWN"}, {**BODY, "size": ""}, {**BODY, "budget_max_vnd": True},
    {**BODY, "expected_total_vnd": 1}, {**BODY, "budget_max_vnd": -1},
])
def test_invalid_quote_requests(client, body):
    assert client.post("/demo-store/api/quote", json=body).status_code == 422


@pytest.mark.parametrize("config", [
    {"demo_mode": False}, {"ai_mode": "live"}, {"catalog_mode": "live"},
])
def test_store_disabled_outside_explicit_mock_demo(tmp_path, config):
    with TestClient(create_app(replace(settings, db_path=tmp_path / "gate.sqlite3", **config))) as client:
        for path in ["/demo-store/", "/demo-store/api/catalog", "/demo-store/app.js", "/demo-store/style.css"]:
            assert client.get(path).status_code == 404
        assert client.post("/demo-store/api/quote", json=BODY).status_code == 404
        assert client.post("/demo-store/api/compare", json=COMPARE).status_code == 404
        assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 409000}).status_code == 404
