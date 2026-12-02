from datetime import date

from saleai.core.intent import response
from saleai.schemas.shop import IntentDelta, Profile, ShoppingIntent


def test_delta_recomputes_deadline_and_preserves_other_fields():
    current = ShoppingIntent(
        category="ao_so_mi", color="trang", budget_max_vnd=500000, deadline={"kind": "weekday", "weekday": 0}
    )
    result = response(IntentDelta(set={"deadline": {"kind": "days", "days": 4}}), current, None, date(2026, 12, 4))
    assert result.intent.deliver_by == date(2026, 12, 8)
    assert result.intent.color == "trang" and result.changed_fields == ["deadline"]
    cleared = response(IntentDelta(unset=["deadline"]), result.intent, None, date(2026, 12, 4))
    assert cleared.intent.deliver_by is None


def test_unknown_uses_self_budget_but_not_temp():
    profile = Profile(anon_id="8f6c1b52-3c1e-4e0a-9d3e-bbbbbbbbbbbb", default_budget_vnd=500000)
    result = response(ShoppingIntent(), None, profile, date(2026, 12, 4))
    assert result.changed_fields == ["budget_max_vnd"] and result.needs_clarification == ["category"]
    result = response(ShoppingIntent(profile_mode="temp"), None, profile, date(2026, 12, 4))
    assert result.intent.budget_max_vnd is None
