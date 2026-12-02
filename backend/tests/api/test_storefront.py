from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.core import trust
from saleai.main import create_app

BODY = {"offer_id": "gio-oxford-xanhnhat", "size": "L", "budget_max_vnd": 500000}
COMPARE = {"offer_ids": [BODY["offer_id"], "pho-congso-trang"], "size": "L", "priority": "total"}
FIT_PROFILE = {"chest_cm": 92, "shoulder_cm": 44, "fit": "regular"}


def confirm_body(body, quote):
    return {**body, "expected_total_vnd": quote["total_vnd"],
            "expected_price_fingerprint": quote["price_fingerprint"]}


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


def test_compare_by_body_measurements_uses_each_shop_and_reloads_stock(client):
    body = {"offer_ids": [BODY["offer_id"], "moc-slim-trang"], "size": None, "fit_profile": FIT_PROFILE}
    response = client.post("/demo-store/api/compare", json=body)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    result = response.json()
    assert result["sizing_mode"] == "measurements" and result["size"] is None
    assert [item["selected_size"] for item in result["items"]] == ["L", "XL"]
    assert result["items"][1]["stock"]["status"] == "fail"
    assert result["verdict"]["preferred_offer_ids"] == [BODY["offer_id"]]
    client.post("/shop/demo/drift", json={
        "offer_id": "moc-slim-trang", "stock_by_size": {"XL": 3}, "price_vnd": 350000,
    })
    updated = client.post("/demo-store/api/compare", json=body).json()
    assert updated["items"][1]["stock"]["numbers"] == {"size": "XL", "stock": 3}
    assert updated["verdict"]["preferred_offer_ids"] == ["moc-slim-trang"]


def test_measurement_comparison_does_not_guess_missing_chart(client, monkeypatch):
    adapter = client.app.state.shop.adapter
    offers = adapter.list_offers(settings.today)
    monkeypatch.setattr(adapter, "list_offers", lambda day: [
        offer.model_copy(update={"size_chart": None}) if offer.offer_id == BODY["offer_id"] else offer
        for offer in offers
    ])
    body = {"offer_ids": COMPARE["offer_ids"], "fit_profile": FIT_PROFILE}
    result = client.post("/demo-store/api/compare", json=body).json()
    assert result["items"][0]["fit_check"]["status"] == "unverified"
    assert result["verdict"]["status"] == "unverified" and result["verdict"]["preferred_offer_ids"] == []


@pytest.mark.parametrize("sizing", [{}, {"size": None}, {"size": "L", "fit_profile": FIT_PROFILE}])
def test_compare_requires_exactly_one_sizing_mode(client, sizing):
    assert client.post("/demo-store/api/compare", json={"offer_ids": COMPARE["offer_ids"], **sizing}
                       ).status_code == 422


def test_measurement_compare_rejects_non_shirt_categories(client):
    products = client.get("/demo-store/api/catalog").json()["products"]
    trousers = next(product for product in products if product["category"] == "quan_tay")
    body = {"offer_ids": [BODY["offer_id"], trousers["offer_id"]], "fit_profile": FIT_PROFILE}
    assert client.post("/demo-store/api/compare", json=body).status_code == 422


def test_compare_trust_uses_entire_catalog_and_stays_visible_at_checkout(client):
    suspicious = "nghi-van-01-den"
    body = {**COMPARE, "offer_ids": [BODY["offer_id"], suspicious]}
    result = client.post("/demo-store/api/compare", json=body).json()
    assert result["items"][1]["trust"]["reason"] == "price_anomaly"
    assert result["verdict"]["preferred_offer_ids"] == []
    quote = client.post("/demo-store/api/quote", json={**BODY, "offer_id": suspicious}).json()
    assert any(c["reason"] == "price_anomaly" for c in quote["checks"])


def test_catalog_cards_expose_full_catalog_trust_evidence(client):
    offers = client.app.state.shop.adapter.list_offers(settings.today)
    medians = trust.category_medians(offers)
    suspicious = next(offer for offer in offers if offer.offer_id == "nghi-van-01-den")
    response = client.get("/demo-store/api/catalog")
    assert response.status_code == 200
    cards = {item["offer_id"]: item for item in response.json()["products"]}
    warning = cards[suspicious.offer_id]["trust"]
    assert warning == trust.check(suspicious, medians[suspicious.category]).model_dump(mode="json")
    assert warning["reason"] == "price_anomaly" and warning["status"] == "unverified"
    assert cards[BODY["offer_id"]]["trust"] is None


def test_catalog_cards_without_price_or_review_evidence_have_no_warning(client, monkeypatch):
    adapter = client.app.state.shop.adapter
    offer = adapter.get_offer(BODY["offer_id"], settings.today)
    unknown = offer.model_copy(update={"price_vnd": 1, "rating": None, "review_count": 0})
    monkeypatch.setattr(adapter, "list_offers", lambda day: [unknown])
    response = client.get("/demo-store/api/catalog")
    assert response.status_code == 200 and response.json()["products"][0]["trust"] is None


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
    result = client.post("/demo-store/api/confirm", json=confirm_body(BODY, quote))
    assert result.status_code == 200
    assert result.json()["simulated"] is True
    assert result.json()["order_id"].startswith("DEMO-")
    after = client.app.state.shop.adapter.get_offer(BODY["offer_id"], settings.today)
    assert before.stock_by_size == after.stock_by_size


def test_confirmation_rechecks_price_and_stock(client):
    old = client.post("/demo-store/api/quote", json=BODY).json()
    client.post("/shop/demo/drift", json={"offer_id": BODY["offer_id"], "price_vnd": 419000})
    assert client.post("/demo-store/api/confirm", json=confirm_body(BODY, old)).status_code == 409
    quote = client.post("/demo-store/api/quote", json=BODY).json()
    assert quote["total_vnd"] == 429000
    client.post("/shop/demo/drift", json={"offer_id": BODY["offer_id"], "stock_by_size": {"L": 0}})
    assert client.post("/demo-store/api/confirm", json=confirm_body(BODY, quote)).status_code == 409


def test_confirmation_rejects_changed_breakdown_with_the_same_total(client, monkeypatch):
    adapter = client.app.state.shop.adapter
    offers = adapter.list_offers(settings.today)
    old = client.post("/demo-store/api/quote", json=BODY).json()
    new_offers = [
        offer.model_copy(update={"price_vnd": 409000, "shipping_fee_vnd": 20000})
        if offer.offer_id == BODY["offer_id"] else offer
        for offer in offers
    ]
    monkeypatch.setattr(adapter, "list_offers", lambda day: new_offers)
    fresh = client.post("/demo-store/api/quote", json=BODY).json()
    assert old["total_vnd"] == fresh["total_vnd"] == 409000
    assert old["price_fingerprint"] != fresh["price_fingerprint"]
    assert client.post("/demo-store/api/confirm", json=confirm_body(BODY, old)).status_code == 409
    assert client.post("/demo-store/api/confirm", json=confirm_body(BODY, fresh)).status_code == 200


def test_fit_preview_uses_each_shops_chart_and_color_stock(client):
    response = client.post("/demo-store/api/fit", json={"offer_id": BODY["offer_id"], "fit_profile": FIT_PROFILE})
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    result = response.json()
    assert result["recommended_size"] == "L"
    assert result["fit_check"]["numbers"] == {"size": "L", "need_chest_cm": 100, "row_chest_cm": 102}
    assert result["stock"]["numbers"]["stock"] == 3
    slim = client.post("/demo-store/api/fit", json={"offer_id": "moc-slim-trang", "fit_profile": FIT_PROFILE})
    assert slim.status_code == 200
    assert slim.json()["recommended_size"] == "XL"
    assert slim.json()["stock"]["status"] == "fail"


def test_fit_quote_and_confirm_verify_selected_size_again(client, monkeypatch):
    fitted = {**BODY, "fit_profile": FIT_PROFILE}
    quote = client.post("/demo-store/api/quote", json=fitted).json()
    assert quote["can_confirm"] is True and quote["total_vnd"] == 409000
    small = {**fitted, "size": "M"}
    quote_small = client.post("/demo-store/api/quote", json=small).json()
    assert next(check for check in quote_small["checks"] if check["name"] == "size")["status"] == "fail"
    assert quote_small["can_confirm"] is False
    assert client.post("/demo-store/api/confirm", json=confirm_body(small, quote_small)).status_code == 409
    confirm = confirm_body(fitted, quote)
    assert client.post("/demo-store/api/confirm", json=confirm).status_code == 200
    adapter = client.app.state.shop.adapter
    original = adapter.get_offer(BODY["offer_id"], settings.today)
    monkeypatch.setattr(adapter, "list_offers", lambda day: [original.model_copy(update={"size_chart": None})])
    assert client.post("/demo-store/api/confirm", json=confirm).status_code == 409


def test_fit_ignores_unsupported_categories_and_rejects_invalid_measurements(client):
    products = client.get("/demo-store/api/catalog").json()["products"]
    trousers = next(product for product in products if product["category"] == "quan_tay" and product["sizes"])
    fit = {"offer_id": trousers["offer_id"], "fit_profile": FIT_PROFILE}
    assert client.post("/demo-store/api/fit", json=fit).status_code == 422
    assert client.post("/demo-store/api/quote", json={**fit, "size": trousers["sizes"][0]}).status_code == 422
    for invalid in [True, "92", 0, 250]:
        body = {"offer_id": BODY["offer_id"], "fit_profile": {**FIT_PROFILE, "chest_cm": invalid}}
        assert client.post("/demo-store/api/fit", json=body).status_code == 422


@pytest.mark.parametrize("updates", [{"shipping_fee_vnd": None}, {"stock_by_size": None}])
def test_api_blocks_confirmation_when_data_is_missing(client, monkeypatch, updates):
    adapter = client.app.state.shop.adapter
    previous = client.post("/demo-store/api/quote", json=BODY).json()
    original = adapter.get_offer(BODY["offer_id"], settings.today)
    monkeypatch.setattr(adapter, "list_offers", lambda day: [original.model_copy(update=updates)])
    response = client.post("/demo-store/api/quote", json=BODY)
    assert response.status_code == 200
    assert response.json()["can_confirm"] is False
    assert client.post("/demo-store/api/confirm", json=confirm_body(BODY, previous)).status_code == 409


def test_unknown_product_and_untrusted_confirmation(client):
    assert client.post("/demo-store/api/quote", json={**BODY, "offer_id": "missing"}).status_code == 404
    quote = client.post("/demo-store/api/quote", json=BODY).json()
    confirm = confirm_body(BODY, quote)
    for value in [True, "409000", -1]:
        response = client.post("/demo-store/api/confirm", json={**confirm, "expected_total_vnd": value})
        assert response.status_code == 422
    assert client.post("/demo-store/api/confirm", json={**confirm, "expected_total_vnd": 1}).status_code == 409
    assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 409000}).status_code == 422
    assert client.post("/demo-store/api/confirm", json={**confirm, "expected_price_fingerprint": "0" * 64}
                       ).status_code == 409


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
        assert client.post("/demo-store/api/fit", json={"offer_id": BODY["offer_id"], "fit_profile": FIT_PROFILE}
                           ).status_code == 404
        assert client.post("/demo-store/api/confirm", json={**BODY, "expected_total_vnd": 409000}).status_code == 404
