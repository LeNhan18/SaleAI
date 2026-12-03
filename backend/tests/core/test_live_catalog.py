from datetime import datetime

from saleai.core import rank
from saleai.schemas.shop import Offer, ShoppingIntent


def test_live_catalog_distinguishes_price_stock_and_fit():
    offer = Offer(
        offer_id="polido-1-2", product_id="polido-1", shop_id="polido", shop_name="POLIDO",
        title="Sơ mi test", url="https://polido.vn/test/", color=None, color_label="Chưa rõ",
        category="ao_so_mi", source="woocommerce", price_vnd=400000,
        variant_size="L", in_stock=True, checked_at=datetime.fromisoformat("2026-12-04T09:00:00+07:00"),
    )
    intent = ShoppingIntent(category="ao_so_mi", color="trang", budget_max_vnd=500000, deliver_by="2026-12-06")
    results, _, _ = rank.run([offer], intent, None)
    result = results[0]
    checks = {check.name: check for check in result.checks}
    assert result.total_vnd is None and result.recommended_size is None
    assert checks["budget"].status == "unverified"
    assert checks["stock"].status == "pass" and checks["stock"].numbers["stock"] is None
    assert checks["size"].status == "unverified" and checks["delivery"].status == "unverified"
    assert checks["color"].reason == "color_unknown"
    wrong_size = rank.evaluate(offer, intent, None, "M")
    assert wrong_size.checks[1].status == "fail" and wrong_size.checks[2].status == "unverified"
    _, rejected, _ = rank.run([offer], intent.model_copy(update={"budget_max_vnd": 399999}), None)
    assert rejected[0].checks[0].reason == "over_budget"
    extra = offer.model_copy(update={"product_id": "polido-3", "offer_id": "polido-3-4", "price_vnd": 530000})
    results, _, relax = rank.run(
        [offer, offer.model_copy(update={"offer_id": "polido-1-5"}), extra,
         extra.model_copy(update={"offer_id": "polido-3-6"})],
        intent,
        None,
    )
    assert len(results) == 1
    assert [(suggestion.new_value, suggestion.extra_results) for suggestion in relax] == [(550000, 1)]
