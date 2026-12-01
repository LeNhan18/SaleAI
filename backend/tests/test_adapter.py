from datetime import date

import pytest

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.config import REPO_ROOT

TODAY = date(2026, 12, 4)


def test_default_paths_and_catalog():
    assert (REPO_ROOT / "data/catalog/products.json").is_file()
    adapter = MockMarketplaceAdapter()
    offers = adapter.list_offers(TODAY)
    assert len(offers) == 58
    assert len({o.offer_id for o in offers}) == 58
    oxford = adapter.get_offer("gio-oxford-xanhnhat", TODAY)
    assert oxford.price_vnd == 399000
    assert oxford.eta_from == date(2026, 12, 5)
    assert oxford.eta_to == date(2026, 12, 6)
    assert any(o.shipping_fee_vnd is None for o in offers)
    assert any(o.size_chart is None for o in offers)
    assert adapter.get_offer("unknown", TODAY) is None


def test_drift_isolated_and_reset():
    adapter = MockMarketplaceAdapter()
    original = adapter.get_offer("gio-oxford-xanhnhat", TODAY)
    adapter.drift(original.offer_id, TODAY, price_vnd=419000, stock_by_size={"L": 0})
    updated = adapter.get_offer(original.offer_id, TODAY)
    assert updated.price_vnd == 419000
    assert updated.stock_by_size == {"M": 4, "L": 0, "XL": 2}
    assert original.stock_by_size["L"] == 3
    assert adapter.get_offer("gio-oxford-trang", TODAY).price_vnd == 399000
    assert MockMarketplaceAdapter().get_offer(original.offer_id, TODAY).price_vnd == 399000
    with pytest.raises(ValueError):
        adapter.drift(original.offer_id, TODAY, stock_by_size={"L": -1})
    with pytest.raises(KeyError):
        adapter.drift("unknown", TODAY, price_vnd=1)
    adapter.reset()
    assert adapter.get_offer(original.offer_id, TODAY).price_vnd == 399000
    assert adapter.get_offer(original.offer_id, TODAY).stock_by_size["L"] == 3


def test_drift_rejects_changes_that_would_invalidate_catalog():
    adapter = MockMarketplaceAdapter()
    original = adapter.get_offer("gio-oxford-xanhnhat", TODAY)
    # Giả lập catalog có voucher lớn hơn phí giao nhưng vẫn hợp lệ ở giá niêm yết.
    product = next(item for item in adapter._products if item["product_id"] == original.product_id)
    product["momo_voucher_vnd"] = 50_000
    with pytest.raises(ValueError):
        adapter.drift(original.offer_id, TODAY, price_vnd=0, stock_by_size={"L": 0})
    unchanged = adapter.get_offer(original.offer_id, TODAY)
    assert unchanged.price_vnd == original.price_vnd
    assert unchanged.stock_by_size == original.stock_by_size
