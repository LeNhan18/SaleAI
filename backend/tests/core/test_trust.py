import datetime as dt
from datetime import date

import pytest

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import rank, total, trust
from saleai.schemas.shop import Measurements, Offer, Profile, ShoppingIntent

TODAY = date(2026, 12, 4)


def make(offer_id="a-1", **changes) -> Offer:
    data = {
        "offer_id": offer_id, "product_id": offer_id, "shop_id": "shop", "shop_name": "Shop (HƯ CẤU)",
        "title": "Áo", "url": "https://example.com/saleai-demo/x", "color": "den", "color_label": "Đen",
        "category": "ao_thun", "price_vnd": 200000, "shipping_fee_vnd": 25000, "rating": 4.5, "review_count": 50,
        "checked_at": dt.datetime(2026, 12, 4, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=7))),
    }
    return Offer(**{**data, **changes})


def test_normal_offer_has_no_trust_check():
    assert trust.check(make(), 200000) is None
    assert trust.check(make()) is None


def test_price_anomaly_boundary_is_strictly_below_half_median():
    median = 200000
    assert trust.check(make(price_vnd=100000), median) is None  # đúng 50% chưa bị cảnh báo
    flagged = trust.check(make(price_vnd=99999), median)
    assert (flagged.name, flagged.status, flagged.reason) == ("trust", "unverified", "price_anomaly")
    assert flagged.numbers["median_price_vnd"] == 200000
    assert trust.check(make(price_vnd=99999), None) is None


def test_category_medians_need_three_offers_and_ignore_khac():
    two = [make("a", price_vnd=100000), make("b", price_vnd=300000)]
    assert trust.category_medians(two) == {}
    three = [*two, make("c", price_vnd=200000), make("d", category="vay", price_vnd=1)]
    assert trust.category_medians(three) == {"ao_thun": 200000}
    even = [make(str(i), price_vnd=p) for i, p in enumerate([100000, 200000, 300000, 400000])]
    assert trust.category_medians(even) == {"ao_thun": 250000}
    others = [make(str(i), category="khac", price_vnd=p) for i, p in enumerate([1, 1000000, 1000000])]
    assert trust.category_medians(others) == {}


def test_price_anomaly_preserves_the_fractional_median_used_at_the_boundary():
    offers = [make(str(i), price_vnd=p) for i, p in enumerate([100000, 200000, 200001, 300000])]
    result = trust.check(offers[0], trust.category_medians(offers)["ao_thun"])
    assert result.reason == "price_anomaly"
    assert result.numbers["median_price_vnd"] == 200000.5
    assert "200.000,5đ" in result.message


def test_median_and_price_warning_remain_exact_for_large_integers():
    middle = 10**400
    offers = [make(str(index), price_vnd=price)
              for index, price in enumerate([middle // 2, middle, middle + 1, 2 * middle])]
    median = trust.category_medians(offers)["ao_thun"]
    result = trust.check(offers[0], median)
    assert result.reason == "price_anomaly"
    assert result.numbers["median_price_vnd"] == f"{middle}.5"
    assert not trust.price_anomaly(make(price_vnd=(middle // 2) + 1), median)


def test_trust_evidence_uses_strings_beyond_browser_safe_integers():
    price = 2**53 + 1
    center = 2 * price + 1
    result = trust.check(make(price_vnd=price), center)
    assert result.numbers == {"price_vnd": str(price), "median_price_vnd": str(center)}


def test_unknown_shipping_prevents_cheapest_in_group_claim():
    offers = [make("a"), make("b", price_vnd=180000), make("c", shipping_fee_vnd=None)]
    results, _, _ = rank.run(offers, ShoppingIntent(), None)
    cheaper = next(result for result in results if result.offer.offer_id == "b")
    assert "Rẻ nhất trong nhóm" not in cheaper.reasons
    assert "Rẻ hơn 20.000đ" in cheaper.reasons


def test_low_reviews_boundary_and_null_rating():
    assert trust.check(make(review_count=9)).reason == "low_reviews"
    assert trust.check(make(review_count=10)) is None
    assert trust.check(make(rating=None, review_count=0)) is None  # nguồn thật không có đánh giá: không đoán
    assert trust.check(make(rating=0.0, review_count=0)).reason == "low_reviews"


@pytest.mark.parametrize(("url", "shop_id", "source", "mismatch"), [
    ("https://example.com/saleai-demo/x", "shop", "mock_catalog", False),
    ("https://evil.example.net/saleai-demo/x", "shop", "mock_catalog", True),
    ("https://example.com.evil.net/x", "shop", "mock_catalog", True),
    ("https://example.com@evil.net/x", "shop", "mock_catalog", True),
    ("https://www.example.com/x", "shop", "mock_catalog", True),
    ("https://polido.vn/san-pham", "polido", "woocommerce", False),
    ("https://www.polido.vn/san-pham", "polido", "woocommerce", False),
    ("https://POLIDO.vn/san-pham", "polido", "woocommerce", False),
    ("https://myo.vn/san-pham", "polido", "woocommerce", True),
    ("https://polido.vn.evil.net/x", "polido", "woocommerce", True),
    ("https://polido.vn/x", "unknown-shop", "woocommerce", True),
    ("not a url", "shop", "mock_catalog", True),
])
def test_url_mismatch(url, shop_id, source, mismatch):
    result = trust.check(make(url=url, shop_id=shop_id, source=source))
    assert (result is not None and result.reason == "url_mismatch") is mismatch


def test_multiple_signals_make_one_check_with_first_reason_and_all_messages():
    offer = make(price_vnd=50000, review_count=2, url="https://evil.net/x")
    result = trust.check(offer, 200000)
    assert result.reason == "price_anomaly" and result.status == "unverified"
    assert result.message.count(";") == 2
    assert "2 đánh giá" in result.message and "Liên kết" in result.message
    only_two = trust.check(make(review_count=2, url="https://evil.net/x"))
    assert only_two.reason == "low_reviews"


def profile():
    return Profile(anon_id="8f6c1b52-3c1e-4e0a-9d3e-111111111111", measurements=Measurements(chest_cm=92))


def test_rank_adds_trust_without_changing_total_or_dropping_offer():
    offers = [make("a", price_vnd=200000), make("b", price_vnd=210000), make("c", price_vnd=220000),
              make("sus", price_vnd=40000, review_count=2)]
    intent = ShoppingIntent(category="ao_thun")
    results, rejected, _ = rank.run(offers, intent, profile())
    by_id = {r.offer.offer_id: r for r in results + rejected}
    sus = by_id["sus"]
    assert [c.reason for c in sus.checks if c.name == "trust"] == ["price_anomaly"]
    assert not sus.all_pass and sus in results  # không bị loại
    assert sus.total_vnd == total.compute(sus.offer) == 65000
    assert all(c.name != "trust" for r in results + rejected if r.offer.offer_id != "sus" for c in r.checks)
    assert all(c.status != "fail" for c in sus.checks if c.name == "trust")


def test_unverified_trust_ranks_after_fully_passing_offers():
    mock = MockMarketplaceAdapter().list_offers(TODAY)
    intent = ShoppingIntent(category="ao_thun", color="den", budget_max_vnd=500000)
    results, _ = rank._partition(mock, intent, profile())  # danh sách đầy đủ, chưa cắt top 5
    flagged = [r for r in results if any(c.name == "trust" for c in r.checks)]
    assert {r.offer.product_id for r in flagged} == {"nghi-van-01", "nghi-van-02"}
    assert not any(r.all_pass for r in flagged)
    seen_unverified = False
    for r in results:
        seen_unverified = seen_unverified or not r.all_pass
        assert not (seen_unverified and r.all_pass)


def test_demo_catalog_only_flags_the_suspicious_products():
    offers = MockMarketplaceAdapter().list_offers(TODAY)
    medians = trust.category_medians(offers)
    flagged = {o.product_id: trust.check(o, medians.get(o.category)).reason
               for o in offers if trust.check(o, medians.get(o.category))}
    assert flagged == {"nghi-van-01": "price_anomaly", "nghi-van-02": "low_reviews"}
    assert all("(HƯ CẤU)" in o.shop_name and o.url.startswith("https://example.com/saleai-demo/") for o in offers)
