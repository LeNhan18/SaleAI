from datetime import date

import pytest

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import storefront


@pytest.fixture
def offer():
    return MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))


def test_quote_total_budget_and_unknown_fit(offer):
    result = storefront.quote(offer, "L", 409000)
    assert result["total_vnd"] == 409000
    assert result["can_confirm"] is True
    checks = {check["name"]: check for check in result["checks"]}
    assert checks["budget"]["status"] == "pass"
    assert checks["size"]["status"] == "unverified"
    assert checks["stock"]["numbers"]["stock"] == 3
    assert storefront.quote(offer, "L", 408999)["can_confirm"] is False


@pytest.mark.parametrize("updates", [
    {"shipping_fee_vnd": None}, {"stock_by_size": None}, {"stock_by_size": {"L": 0}},
])
def test_cannot_confirm_missing_shipping_unknown_or_empty_stock(offer, updates):
    assert storefront.quote(offer.model_copy(update=updates), "L", None)["can_confirm"] is False


def test_catalog_keeps_unknowns_and_size_options(offer):
    product = storefront.product(offer.model_copy(update={"shipping_fee_vnd": None}))
    assert product["total_vnd"] is None
    assert product["sizes"] == ["M", "L", "XL"]
    assert product["source"] == "mock_catalog"


def test_compare_prefers_verified_delivered_price_or_return_days_and_keeps_input_order(offer):
    cheap = offer.model_copy(update={"offer_id": "cheap", "price_vnd": 398000, "shipping_fee_vnd": 80000,
                                     "return_days": 30})
    sold_out = offer.model_copy(update={"offer_id": "sold-out", "price_vnd": 299000, "stock_by_size": {"L": 0}})
    selected = [cheap, sold_out, offer]
    result = storefront.compare(selected, "L", "total", {})
    assert [item["offer_id"] for item in result["items"]] == ["cheap", "sold-out", offer.offer_id]
    assert [item["total_vnd"] for item in result["items"]] == [458000, 309000, 409000]
    assert result["items"][1]["stock"]["reason"] == "out_of_stock"
    assert result["verdict"]["status"] == "pass"
    assert result["verdict"]["preferred_offer_ids"] == [offer.offer_id]
    assert storefront.compare(selected, "L", "returns", {})["verdict"]["preferred_offer_ids"] == ["cheap"]


@pytest.mark.parametrize("updates,priority", [
    ({"shipping_fee_vnd": None}, "total"), ({"stock_by_size": None}, "total"),
    ({"shipping_fee_vnd": None}, "returns"), ({"return_days": None}, "returns"),
    ({"review_count": 1}, "total"),
])
def test_compare_does_not_name_winner_with_missing_evidence(offer, updates, priority):
    other = offer.model_copy(update={"offer_id": "other", **updates})
    result = storefront.compare([offer, other], "L", priority, {})
    assert result["verdict"]["status"] == "unverified"
    assert result["verdict"]["preferred_offer_ids"] == []
    if "shipping_fee_vnd" in updates:
        assert result["items"][1]["total_vnd"] is None


def test_compare_equal_values_and_all_unavailable(offer):
    other = offer.model_copy(update={"offer_id": "other"})
    assert storefront.compare([offer, other], "L", "total", {})["verdict"]["preferred_offer_ids"] == [
        offer.offer_id, "other",
    ]
    empty = [item.model_copy(update={"stock_by_size": {"L": 0}}) for item in [offer, other]]
    result = storefront.compare(empty, "L", "returns", {})
    assert result["verdict"]["status"] == "fail" and result["verdict"]["preferred_offer_ids"] == []


def test_delivery_comparison_uses_latest_date_and_requires_valid_range(offer):
    slower = offer.model_copy(update={
        "offer_id": "slower", "eta_from": date(2026, 12, 4), "eta_to": date(2026, 12, 7),
    })
    result = storefront.compare([slower, offer], "L", "delivery", {})
    assert result["items"][0]["eta_to"] == "2026-12-07"
    assert result["verdict"]["preferred_offer_ids"] == [offer.offer_id]

    for start in [None, date(2027, 1, 1)]:
        invalid = slower.model_copy(update={"eta_from": start})
        result = storefront.compare([offer, invalid], "L", "delivery", {})
        assert result["verdict"]["status"] == "unverified"
        assert result["verdict"]["preferred_offer_ids"] == []


def test_storefront_shows_applied_voucher_or_unknown_shipping(offer):
    capped = offer.model_copy(update={"verified_discount_vnd": 424000})
    unknown = offer.model_copy(update={"offer_id": "unknown", "shipping_fee_vnd": None})
    quote = storefront.quote(capped, "L", 0)
    result = storefront.compare([capped, unknown], "L", "total", {})
    assert quote["total_vnd"] == result["items"][0]["total_vnd"] == 0
    assert quote["applied_momo_voucher_vnd"] == result["items"][0]["applied_momo_voucher_vnd"] == 5000
    assert quote["momo_voucher_vnd"] == 20000
    assert result["items"][1]["applied_momo_voucher_vnd"] is None
