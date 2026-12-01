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
