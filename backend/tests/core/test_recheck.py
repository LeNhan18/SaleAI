from datetime import date

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import rank, recheck
from saleai.core.intent import finalize
from saleai.schemas.shop import DeadlineSpec, Profile, ShoppingIntent


def test_finalize_defaults_and_dates():
    profile = Profile(anon_id="8f6c1b52-3c1e-4e0a-9d3e-bbbbbbbbbbbb", default_budget_vnd=500000)
    intent = ShoppingIntent(deadline=DeadlineSpec(kind="weekday", weekday=0), deliver_by=date(2030, 1, 1))
    result = finalize(intent, profile, date(2026, 12, 4))
    assert result.deliver_by == date(2026, 12, 6) and result.budget_max_vnd == 500000
    assert (
        finalize(intent.model_copy(update={"profile_mode": "temp"}), profile, date(2026, 12, 4)).budget_max_vnd is None
    )


def test_compare_shipping_stock_and_stale():
    offer = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    intent = ShoppingIntent(budget_max_vnd=500000)
    before = rank.evaluate(offer, intent, None)
    after = rank.evaluate(
        offer.model_copy(update={"shipping_fee_vnd": 99000, "stock_by_size": {"L": 0}}),
        intent,
        None,
        "L",
    )
    changes = recheck.compare(before, after, "L")
    assert [c.field for c in changes] == ["shipping_fee_vnd", "stock_by_size.L"]
    assert recheck.status(after, changes) == "no_longer_fits"
    assert recheck.status(before, []) == "unchanged"
    stale = recheck.stale(before)
    assert not stale.all_pass and stale.checks[0].status == "unverified"
    assert before.checks[0].status == "pass"


def test_compare_verified_discount_delivery_and_returns():
    offer = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    intent = ShoppingIntent(budget_max_vnd=500000)
    before = rank.evaluate(offer, intent, None, "L")
    after = rank.evaluate(offer.model_copy(update={
        "verified_discount_vnd": 10000, "eta_from": None, "eta_to": date(2026, 12, 7), "return_days": 14,
    }), intent, None, "L")
    assert {change.field: (change.before, change.after) for change in recheck.compare(before, after, "L")} == {
        "verified_discount_vnd": (0, 10000),
        "eta_from": ("2026-12-05", None),
        "eta_to": ("2026-12-06", "2026-12-07"),
        "return_days": (7, 14),
    }
