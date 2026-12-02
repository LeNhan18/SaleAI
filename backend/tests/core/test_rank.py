import json
from datetime import date
from pathlib import Path

import pytest

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import rank
from saleai.schemas.shop import Profile, ShoppingIntent

MOCKS = Path(__file__).resolve().parents[1] / "fixtures/frontend"


def fixture(name):
    return json.loads((MOCKS / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["search_white", "search_lightblue"])
def test_demo_numbers_order_reasons_and_scores(name):
    expected = fixture(name)
    intent = ShoppingIntent.model_validate(expected["intent"])
    profile = Profile.model_validate(fixture("profile"))
    results, rejected, relax = rank.run(MockMarketplaceAdapter().list_offers(date(2026, 12, 4)), intent, profile)
    for actual, wanted in [(results, expected["results"]), (rejected, expected["rejected"])]:
        assert [r.offer.offer_id for r in actual] == [r["offer"]["offer_id"] for r in wanted]
        for r, e in zip(actual, wanted, strict=True):
            assert r.total_vnd == e["total_vnd"]
            assert r.recommended_size == e["recommended_size"]
            assert r.score == e["score"]
            assert r.all_pass == e["all_pass"]
            assert r.reasons == e["reasons"]
            assert [{k: v for k, v in c.model_dump().items() if k != "message"} for c in r.checks] == [
                {k: v for k, v in c.items() if k != "message"} for c in e["checks"]]
    assert [r.model_dump(mode="json") for r in relax] == expected["relax_suggestions"]


def test_rank_limits_unknown_data_relax_and_score_properties():
    offers = MockMarketplaceAdapter().list_offers(date(2026, 12, 4))
    intent = ShoppingIntent(category="ao_thun", budget_max_vnd=200000)
    results, rejected, relax = rank.run(offers, intent, None)
    assert len(results) <= 5 and len(rejected) <= 5
    assert all(not any(c.status == "fail" for c in r.checks) for r in results)
    assert all(any(c.status == "unverified" for c in r.checks) for r in results)
    assert all(0 <= r.score <= 1 for r in results + rejected)
    oxford = next(o for o in offers if o.offer_id == "gio-oxford-xanhnhat")
    intent = ShoppingIntent(budget_max_vnd=500000)
    assert rank.score(oxford, intent, 100, 102) == 0.88
    dearer = oxford.model_copy(update={"price_vnd": 419000, "offer_id": "arbitrary"})
    assert rank.score(dearer, intent, 100, 102) == 0.86
    avoided = intent.model_copy(update={"material_avoid": ["cotton"]})
    assert rank.score(oxford, avoided, 100, 102) < rank.score(oxford, intent, 100, 102)
    assert rank.score(oxford, intent, None, None) < rank.score(oxford, intent, 100, 102)
    assert rank.score(oxford.model_copy(update={"review_count": 0}), intent, 100, 102) < 0.88
    assert rank.score(oxford, intent.model_copy(update={"keywords": ["Oxford"]}), 100, 102) > 0.88
    # Gợi ý dựa trên các mẫu sẽ hiện sau khi áp giới hạn kết quả.
    tiny = intent.model_copy(update={"budget_max_vnd": 400000, "color": "xanh_nhat"})
    _, _, relax = rank.run(offers, tiny, Profile.model_validate(fixture("profile")))
    assert any(r.new_value == 450000 and r.extra_results == 1 for r in relax)


def test_selected_size_must_fit_measurements():
    offer = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    profile = Profile.model_validate(fixture("profile"))
    intent = ShoppingIntent.model_validate(fixture("search_lightblue")["intent"])
    small = rank.evaluate(offer, intent, profile, "M")
    assert not small.all_pass
    assert next(c for c in small.checks if c.name == "size").reason == "size_not_found"
    unknown = rank.evaluate(offer, intent, profile, "XXL")
    assert next(c for c in unknown.checks if c.name == "size").status == "unverified"
    larger = rank.evaluate(offer, intent, profile, "XL")
    assert larger.all_pass and larger.recommended_size == "XL"


def test_incomplete_deadline_is_unverified():
    offer = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    intent = ShoppingIntent(deadline={"kind": "weekday"})
    result = rank.evaluate(offer, intent, None)
    check = next(c for c in result.checks if c.name == "delivery")
    assert check.status == "unverified" and check.reason == "eta_unknown"


def test_score_caps_contributions_before_dividing_large_integers():
    offer = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    huge = 10**400
    capped_returns = offer.model_copy(update={"return_days": huge})
    intent = ShoppingIntent(budget_max_vnd=500000)
    assert rank.score(capped_returns, intent, 100, 102) == rank.score(offer, intent, 100, 102)
    expensive = offer.model_copy(update={"price_vnd": huge})
    assert rank.score(expensive, intent, 100, 102) == 0


@pytest.mark.parametrize("mode", ["mock_catalog", "woocommerce"])
@pytest.mark.parametrize("field", ["budget_max_vnd", "deliver_by"])
def test_relax_counts_new_visible_products_only(mode, field):
    day = date(2026, 12, 4)
    base = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", day)
    profile = Profile.model_validate(fixture("profile"))
    intent = ShoppingIntent(category="ao_so_mi", budget_max_vnd=400000, deliver_by=date(2026, 12, 6))
    offers = []
    for index in range(10):
        polido = index % 2 == 0
        override = {
            "offer_id": str(index),
            "product_id": str(index // 2) if mode == "woocommerce" and index < 4 else str(index),
            "source": mode,
        }
        if mode == "woocommerce":
            host = "polido.vn" if polido else "myo.vn"
            override.update({"shop_id": host.split(".")[0], "url": f"https://{host}/san-pham/mau"})
        if field == "budget_max_vnd":
            override["price_vnd"] = 369000 if index < 2 else 409000
        else:
            override["price_vnd"] = 369000
            override["eta_from"] = date(2026, 12, 5 if index < 2 else 7)
            override["eta_to"] = date(2026, 12, 6 if index < 2 else 8)
        offers.append(base.model_copy(update=override))
    before, _, relax = rank.run(offers, intent, profile)
    suggestion = next(item for item in relax if item.field == field)
    after, _, _ = rank.run(offers, intent.model_copy(update={field: suggestion.new_value}), profile)
    id_field = "product_id" if mode == "woocommerce" else "offer_id"
    before_ids = {getattr(item.offer, id_field) for item in before}
    after_ids = {getattr(item.offer, id_field) for item in after}
    assert len(before) < 3 and len(after) == len(after_ids) == 5
    assert suggestion.extra_results == len(after_ids - before_ids) < 6
