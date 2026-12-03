import pytest

from saleai.services import shop as shop_service
from saleai.services.shop import ORDER_NOTE
from tests.api.test_live_catalog import live_client, storefront  # noqa: F401
from tests.api.test_shop import setup_search

OFFER = "gio-oxford-xanhnhat"
ORDER_KEYS = {
    "offer_id", "title", "shop_name", "color_label", "size", "price_vnd", "shipping_fee_vnd",
    "verified_discount_vnd", "momo_voucher_vnd", "total_vnd", "eta_from", "eta_to", "return_days", "open_url",
}


def prepare(client, request, **extra):
    return client.post("/shop/order/prepare", json={
        "intent": request["intent"], "anon_id": request["anon_id"], "offer_id": OFFER, "size": "L", **extra,
    })


def test_prepare_unchanged_then_price_drift_then_sold_out(client):
    request, _ = setup_search(client)
    response = prepare(client, request)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"simulated", "recheck_status", "order", "checks", "can_pay", "note"}
    assert body["simulated"] is True and body["note"] == ORDER_NOTE
    assert set(body["order"]) == ORDER_KEYS
    assert body["recheck_status"] == "unchanged" and body["can_pay"] is True
    order = body["order"]
    assert order["total_vnd"] == 409000 and order["size"] == "L" and order["momo_voucher_vnd"] == 20000
    assert (order["price_vnd"], order["shipping_fee_vnd"]) == (399000, 30000)
    assert order["open_url"] == "https://example.com/saleai-demo/gio-oxford"
    assert all(check["status"] == "pass" for check in body["checks"])

    assert client.post("/shop/demo/drift", json={"offer_id": OFFER, "price_vnd": 419000}).is_success
    body = prepare(client, request).json()
    assert body["recheck_status"] == "changed" and body["can_pay"] is True
    assert body["order"]["total_vnd"] == 429000

    assert client.post("/shop/demo/drift", json={"offer_id": OFFER, "stock_by_size": {"L": 0}}).is_success
    body = prepare(client, request).json()
    assert body["recheck_status"] == "no_longer_fits" and body["can_pay"] is False
    assert body["note"] == shop_service.NOTE_FAILED
    assert any(check["status"] == "fail" for check in body["checks"])
    assert client.post("/shop/demo/drift", json={"reset": True}).is_success


def test_prepare_unknown_offer_extra_fields_and_no_payment_endpoint(client):
    request, _ = setup_search(client)
    assert prepare(client, request, offer_id="khong-ton-tai").status_code == 404
    assert prepare(client, request, card_number="4111111111111111").status_code == 422
    assert prepare(client, request, offer_id="").status_code == 422
    for path in ["/shop/order/pay", "/shop/order/confirm", "/shop/payment"]:
        assert client.post(path, json={}).status_code == 404


def test_prepare_unavailable_adapter_cannot_pay(client, monkeypatch):
    request, _ = setup_search(client)
    shop = client.app.state.shop

    def broken(*args, **kwargs):
        raise RuntimeError("adapter down")

    monkeypatch.setattr(shop.adapter, "list_offers", broken)
    body = prepare(client, request).json()
    assert body["recheck_status"] == "unavailable" and body["can_pay"] is False
    assert body["note"] == shop_service.NOTE_UNAVAILABLE
    assert body["order"]["open_url"] == ""
    assert all(check["status"] != "pass" or check["name"] in {"color", "category"} for check in body["checks"])
    different_size = prepare(client, request, size="XL").json()
    assert different_size["order"]["size"] == "XL"
    assert next(check for check in different_size["checks"] if check["name"] == "stock")["numbers"] == {
        "size": "XL", "stock": None,
    }
    assert next(check for check in different_size["checks"] if check["name"] == "size")["numbers"] == {"size": "XL"}
    # Chưa từng search → không có dữ liệu lần trước để dựng phiếu.
    other = {**request, "anon_id": "8f6c1b52-3c1e-4e0a-9d3e-999999999999"}
    assert prepare(client, other).status_code == 503


@pytest.mark.usefixtures("storefront")
def test_woocommerce_offer_never_can_pay(live_client):  # noqa: F811
    client, _ = live_client
    data = {"intent": {"category": "ao_so_mi", "color": "trang", "budget_max_vnd": 500000},
            "anon_id": "8f6c1b52-3c1e-4e0a-9d3e-cccccccccccc"}
    assert client.post("/shop/search", json=data).is_success
    body = client.post("/shop/order/prepare", json={**data, "offer_id": "polido-10-11", "size": "L"}).json()
    assert body["can_pay"] is False and body["simulated"] is True
    assert body["note"] == "Shop chưa công bố phí ship qua API; bạn xác nhận phí ship và thanh toán trên trang shop."
    assert body["order"]["shipping_fee_vnd"] is None and body["order"]["total_vnd"] is None
    assert body["order"]["open_url"].startswith("https://polido.vn/")


def test_suspicious_offer_keeps_trust_warning_on_recheck_and_cannot_be_hidden(client):
    intent = {"category": "ao_thun", "color": "den", "budget_max_vnd": 500000}
    request = {"intent": intent, "anon_id": "8f6c1b52-3c1e-4e0a-9d3e-aaaaaaaaaaaa"}
    found = client.post("/shop/search", json=request).json()
    sus = [r for r in found["results"] + found["rejected"] if r["offer"]["product_id"] == "nghi-van-01"]
    body = client.post("/shop/offers/nghi-van-01-den/recheck", json={**request, "size": "L"}).json()
    trust = [c for c in body["result"]["checks"] if c["name"] == "trust"]
    assert [c["reason"] for c in trust] == ["price_anomaly"] and trust[0]["status"] == "unverified"
    assert body["result"]["total_vnd"] == 59000 + 25000 and not body["result"]["all_pass"]
    for item in sus:
        assert [c["reason"] for c in item["checks"] if c["name"] == "trust"] == ["price_anomaly"]


def test_note_when_mock_shipping_is_unknown(client):
    body = client.post("/shop/order/prepare", json={
        "intent": {"category": "ao_thun", "color": "den", "budget_max_vnd": 500000},
        "anon_id": "8f6c1b52-3c1e-4e0a-9d3e-aaaaaaaaaaaa", "offer_id": "mau-demo-01-den", "size": "L",
    }).json()
    assert body["order"]["total_vnd"] is None and body["can_pay"] is False
    assert body["note"] == "Chưa xác minh phí ship nên chưa chuẩn bị thanh toán."


def test_prepared_order_shows_only_applied_discount_and_voucher(client, monkeypatch):
    request, _ = setup_search(client)
    adapter = client.app.state.shop.adapter
    source = adapter.list_offers
    monkeypatch.setattr(adapter, "list_offers", lambda day: [
        item.model_copy(update={"verified_discount_vnd": 424000}) if item.offer_id == OFFER else item
        for item in source(day)
    ])
    response = prepare(client, request)
    assert response.status_code == 200
    body = response.json()
    assert body["order"]["verified_discount_vnd"] == 424000
    assert body["order"]["momo_voucher_vnd"] == 5000
    assert body["order"]["total_vnd"] == 0
    assert "tối đa bằng số tiền phải trả" in body["note"]


def test_prepared_order_marks_voucher_as_nominal_when_shipping_is_unknown(client, monkeypatch):
    request, _ = setup_search(client)
    adapter = client.app.state.shop.adapter
    source = adapter.list_offers
    monkeypatch.setattr(adapter, "list_offers", lambda day: [
        item.model_copy(update={"shipping_fee_vnd": None}) if item.offer_id == OFFER else item
        for item in source(day)
    ])
    body = prepare(client, request).json()
    assert body["order"]["total_vnd"] is None and body["can_pay"] is False
    assert body["order"]["momo_voucher_vnd"] == 20000
    assert "mệnh giá" in body["note"] and "Chưa xác minh phần được trừ." in body["note"]


@pytest.mark.parametrize("update,can_pay,link", [
    ({"stock_by_size": None}, False, "https://example.com/saleai-demo/gio-oxford"),
    ({"url": "http://example.com/saleai-demo/gio-oxford"}, True, ""),
])
def test_prepare_uses_verified_stock_and_withholds_untrusted_link(client, monkeypatch, update, can_pay, link):
    request, _ = setup_search(client)
    adapter = client.app.state.shop.adapter
    original = adapter.list_offers
    calls = []

    def changed(day):
        calls.append(day)
        return [offer.model_copy(update=update) if offer.offer_id == OFFER else offer for offer in original(day)]

    monkeypatch.setattr(adapter, "list_offers", changed)
    body = prepare(client, request).json()
    assert len(calls) == 1
    assert body["can_pay"] is can_pay and body["order"]["open_url"] == link
    if not can_pay:
        assert body["note"] == shop_service.NOTE_UNKNOWN_STOCK
        assert next(c for c in body["checks"] if c["name"] == "stock")["status"] == "unverified"
    if not link:
        assert next(c for c in body["checks"] if c["name"] == "trust")["reason"] == "url_mismatch"
