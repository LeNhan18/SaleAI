from datetime import datetime
from itertools import permutations

import pytest

from saleai.core.outfit import plan
from saleai.schemas.shop import Offer


def make_offer(offer_id, category="ao_so_mi", **changes):
    return Offer.model_validate({
        "offer_id": offer_id, "product_id": offer_id, "shop_id": "shop-demo",
        "shop_name": "Cửa Hàng Thử (HƯ CẤU)", "title": "Sản phẩm thử",
        "url": "https://example.com/saleai-demo/" + offer_id,
        "category": category, "color": "trang", "color_label": "Trắng",
        "price_vnd": 300000, "shipping_fee_vnd": 30000,
        "stock_by_size": {"M": 3, "L": 3, "XL": 2},
        "rating": 4.8, "review_count": 100,
        "checked_at": datetime.fromisoformat("2026-12-04T09:00:00+07:00"),
        **changes,
    })


def build(offers, budget):
    return plan(offers, "ao_so_mi", "L", "quan_tay", "M", budget)


@pytest.fixture
def outfit():
    return [
        make_offer("top", verified_discount_vnd=20000),
        make_offer("pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000, verified_discount_vnd=10000),
    ]


@pytest.mark.parametrize("budget,status,remaining,over", [
    (740000, "pass", 0, None),
    (740001, "pass", 1, None),
    (739999, "fail", None, 1),
])
def test_budget_boundary_is_inclusive_and_keeps_exact_vnd(outfit, budget, status, remaining, over):
    result = build(outfit, budget)
    assert result.budget_status == status
    assert result.budget_max_vnd == budget
    assert result.total_vnd == 740000
    assert [item.subtotal_vnd for item in result.items] == [310000, 430000]
    assert [item.size for item in result.items] == ["L", "M"]
    assert result.remaining_vnd == remaining and result.over_budget_vnd == over


def test_two_separate_orders_keep_each_shipping_fee_even_at_the_same_shop():
    offers = [
        make_offer("top"),
        make_offer("pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000),
    ]
    result = build(offers, 770000)
    assert result.budget_status == "pass" and result.total_vnd == 770000
    assert [item.shipping_fee_vnd for item in result.items] == [30000, 40000]
    assert [item.subtotal_vnd for item in result.items] == [330000, 440000]
    assert result.remaining_vnd == 0


def test_verified_discounts_are_capped_at_each_gross_price_and_never_make_negative_totals():
    offers = [
        make_offer("free-top", price_vnd=10000, shipping_fee_vnd=1000, verified_discount_vnd=99999),
        make_offer("free-pants", "quan_tay", price_vnd=20000, shipping_fee_vnd=2000, verified_discount_vnd=99999),
    ]
    result = build(offers, 0)
    assert result.budget_status == "pass" and result.total_vnd == 0
    assert [item.verified_discount_vnd for item in result.items] == [11000, 22000]
    assert [item.subtotal_vnd for item in result.items] == [0, 0]
    assert result.remaining_vnd == 0 and result.over_budget_vnd is None


def test_momo_vouchers_are_deferred_to_the_individual_item_checkout():
    offers = [
        make_offer("top", momo_voucher_vnd=20000),
        make_offer("pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000, momo_voucher_vnd=10000),
    ]
    result = build(offers, 770000)
    assert result.budget_status == "pass" and result.total_vnd == 770000
    assert [item.subtotal_vnd for item in result.items] == [330000, 440000]


@pytest.mark.parametrize("changes", [
    {"stock_by_size": None}, {"stock_by_size": {"L": 0}},
    {"stock_by_size": {"XL": 99}}, {"shipping_fee_vnd": None},
])
def test_unavailable_or_unverified_top_is_excluded_and_missing_pair_stays_unverified(changes):
    offers = [make_offer("top", **changes), make_offer("pants", "quan_tay")]
    result = build(offers, 900000)
    assert result.budget_status == "unverified"
    assert result.items == [] and result.total_vnd is None
    assert result.remaining_vnd is None and result.over_budget_vnd is None


@pytest.mark.parametrize("changes", [
    {"stock_by_size": None}, {"stock_by_size": {"M": 0}}, {"shipping_fee_vnd": None},
])
def test_known_alternative_is_chosen_instead_of_unusable_bottom(changes):
    offers = [
        make_offer("top"),
        make_offer("unusable-pants", "quan_tay", price_vnd=1000, **changes),
        make_offer("available-pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000),
    ]
    result = build(offers, 770000)
    assert result.budget_status == "pass" and result.total_vnd == 770000
    assert [item.offer_id for item in result.items] == ["top", "available-pants"]


@pytest.mark.parametrize("budget,top,status,total,remaining,over", [
    (800000, "safe-top", "pass", 770000, 30000, None),
    (650000, "warning-top", "pass", 570000, 80000, None),
    (500000, "warning-top", "fail", 570000, None, 70000),
])
def test_trust_priority_respects_budget_then_prefers_lowest_over_budget(
    budget, top, status, total, remaining, over,
):
    offers = [
        make_offer("safe-top"),
        make_offer("warning-top", price_vnd=100000, review_count=1),
        make_offer("pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000),
    ]
    result = build(offers, budget)
    assert [item.offer_id for item in result.items] == [top, "pants"]
    assert result.budget_status == status and result.total_vnd == total
    assert result.remaining_vnd == remaining and result.over_budget_vnd == over
    assert bool(result.items[0].trust_warning) is (top == "warning-top")


def test_equal_cost_and_trust_choices_are_deterministic_for_every_input_permutation():
    offers = [
        make_offer("a-top"), make_offer("b-top"),
        make_offer("a-pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000),
        make_offer("b-pants", "quan_tay", price_vnd=400000, shipping_fee_vnd=40000),
    ]
    for ordered in permutations(offers):
        result = build(list(ordered), 800000)
        assert [item.offer_id for item in result.items] == ["a-top", "a-pants"]
        assert result.budget_status == "pass" and result.total_vnd == 770000
        assert result.remaining_vnd == 30000 and result.over_budget_vnd is None
