from datetime import date

import pytest
from pydantic import ValidationError

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import deadline, delivery, delta, match, size, stock, total
from saleai.schemas.shop import DeadlineSpec, IntentDelta, Measurements, ShoppingIntent, SizeChart

TODAY = date(2026, 12, 4)


@pytest.fixture
def offer():
    return MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", TODAY)


@pytest.mark.parametrize(("spec", "expected"), [
    (None, None),
    (DeadlineSpec(kind="weekday", weekday=0), date(2026, 12, 6)),
    (DeadlineSpec(kind="weekday", weekday=0, inclusive=True), date(2026, 12, 7)),
    (DeadlineSpec(kind="weekday", weekday=4, inclusive=True), date(2026, 12, 11)),
    (DeadlineSpec(kind="date", date="2026-12-09"), date(2026, 12, 9)),
    (DeadlineSpec(kind="days", days=2), date(2026, 12, 6)),
    (DeadlineSpec(kind="days", days=0), TODAY),
    (DeadlineSpec(kind="days"), None),
    (DeadlineSpec(kind="weekday"), None),
])
def test_deadline(spec, expected):
    assert deadline.resolve(spec, TODAY) == expected


def test_total_boundary_missing_discount(offer):
    assert total.compute(offer) == 409000
    assert total.check_budget(offer, 409000).status == "pass"
    assert total.check_budget(offer, 408999).reason == "over_budget"
    assert total.check_budget(offer, None).status == "unverified"
    assert total.check_budget(offer, None).reason == "no_budget"
    missing = offer.model_copy(update={"shipping_fee_vnd": None})
    assert total.compute(missing) is None
    assert total.check_budget(missing, 500000).status == "unverified"
    assert total.compute(offer.model_copy(update={"verified_discount_vnd": 900000})) == 0


def test_size_ease_body_shoulder_boundaries(offer):
    chart = SizeChart(measure_type="garment", rows=[
        {"size": "S", "chest_cm": 100, "shoulder_cm": 42},
        {"size": "M", "chest_cm": 100, "shoulder_cm": 43},
        {"size": "L", "chest_cm": 106, "shoulder_cm": 45},
    ])
    measurements = Measurements(chest_cm=92, shoulder_cm=44)
    assert size.recommend(chart, measurements, "regular")[:3] == ("M", 100, 100)
    assert size.recommend(chart, measurements, "rong")[0] == "L"
    body = chart.model_copy(update={"measure_type": "body"})
    assert size.recommend(body, measurements, "rong")[1] == 92
    assert size.recommend(offer.size_chart, Measurements(chest_cm=240))[3].reason == "size_not_found"
    assert size.recommend(None, measurements)[3].reason == "no_size_chart"
    assert size.recommend(chart, Measurements())[3].reason == "no_measurements"
    chart.rows[0].chest_cm = None
    assert size.recommend(chart, measurements)[3].status == "unverified"


def test_stock_and_delivery(offer):
    assert stock.check(offer, "L").status == "pass"
    assert stock.check(offer, "S").status == "unverified"
    assert stock.check(offer, None).status == "unverified"
    assert stock.check(offer.model_copy(update={"stock_by_size": None}), "L").status == "unverified"
    assert stock.check(offer.model_copy(update={"stock_by_size": {"L": 0}}), "L").reason == "out_of_stock"
    assert delivery.check(offer, date(2026, 12, 6)).status == "pass"
    assert delivery.check(offer, date(2026, 12, 5)).reason == "may_be_late"
    assert delivery.check(offer, TODAY).reason == "late"
    assert delivery.check(offer, None).reason == "no_deadline"
    assert delivery.check(offer.model_copy(update={"eta_from": None}), TODAY).reason == "eta_unknown"
    assert match.check_color(offer, "trang").reason == "color_mismatch"
    assert match.check_color(offer, None).status == "pass"
    assert match.check_category(offer, "ao_thun").reason == "category_mismatch"
    assert match.check_category(offer, "ao_so_mi").status == "pass"


@pytest.mark.parametrize("field", ["chest_cm", "shoulder_cm"])
@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan"), 0, -1])
def test_invalid_chart_measurements_stay_unverified(field, value):
    row = {"size": "L", "chest_cm": 102, "shoulder_cm": 44, field: value}
    chart = SizeChart(measure_type="garment", rows=[row])
    measurements = Measurements(chest_cm=92, shoulder_cm=44)
    for result in [size.recommend(chart, measurements), size.verify_selected(chart, measurements, "regular", "L")]:
        assert result[0] is None and result[2] is None
        assert result[3].status == "unverified" and result[3].reason == "no_size_chart"
        assert result[3].numbers == {}


def test_ambiguous_size_labels_do_not_choose_one_of_conflicting_rows():
    chart = SizeChart(measure_type="garment", rows=[
        {"size": "L", "chest_cm": 98}, {"size": "L", "chest_cm": 102},
    ])
    body = Measurements(chest_cm=92)
    assert size.recommend(chart, body)[3].status == "unverified"
    assert size.verify_selected(chart, body, "regular", "L")[3].status == "unverified"


def test_delta_preserves_fields_validates_and_unsets():
    intent = ShoppingIntent(category="ao_so_mi", color="trang", budget_max_vnd=500000,
                            inferred_fields=["category", "color"], material_avoid=["Polyester"])
    updated, changed = delta.apply(intent, IntentDelta(set={"color": "xanh_nhat"}))
    assert changed == ["color"]
    assert updated.inferred_fields == ["category"]
    assert intent.color == "trang"
    assert {k: v for k, v in updated.model_dump().items() if k not in {"color", "inferred_fields"}} == {
        k: v for k, v in intent.model_dump().items() if k not in {"color", "inferred_fields"}}
    same, changed = delta.apply(intent, IntentDelta(set={"color": "trang"}))
    assert changed == [] and "color" not in same.inferred_fields
    cleared, changed = delta.apply(intent, IntentDelta(unset=["color", "material_avoid"]))
    assert cleared.color is None and cleared.material_avoid == []
    assert changed == ["color", "material_avoid"]
    with pytest.raises(ValidationError):
        delta.apply(intent, IntentDelta(set={"budget_max_vnd": -1}))
    with pytest.raises(ValueError):
        delta.apply(intent, IntentDelta(set={"color": "den"}, unset=["color"]))
