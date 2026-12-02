from datetime import date

import pytest

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import storefront, trust
from saleai.schemas.shop import Measurements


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


def test_price_fingerprint_tracks_selected_size_and_applied_price_terms(offer):
    quote = storefront.quote(offer, "L", None)
    fit = storefront.quote(offer, "L", None, measurements=Measurements(chest_cm=92), fit="regular")
    assert quote["price_fingerprint"] == fit["price_fingerprint"]
    assert quote["price_fingerprint"] != storefront.quote(offer, "M", None)["price_fingerprint"]
    changed = offer.model_copy(update={"momo_voucher_vnd": 10000, "verified_discount_vnd": 10000})
    fresh = storefront.quote(changed, "L", None)
    assert quote["total_vnd"] == fresh["total_vnd"]
    assert quote["price_fingerprint"] != fresh["price_fingerprint"]


def test_fit_preview_checks_the_shops_chart_then_exact_color_stock(offer):
    body = Measurements(chest_cm=92, shoulder_cm=44)
    result = storefront.fit_preview(offer, body, "regular")
    assert result["recommended_size"] == "L"
    assert result["fit_check"]["numbers"] == {"size": "L", "need_chest_cm": 100, "row_chest_cm": 102}
    assert result["stock"]["numbers"]["stock"] == 3
    slim = MockMarketplaceAdapter().get_offer("moc-slim-trang", date(2026, 12, 4))
    sold_out = storefront.fit_preview(slim, body, "regular")
    assert sold_out["recommended_size"] == "XL" and sold_out["stock"]["status"] == "fail"


def test_fit_preview_explains_oxford_each_size_with_independent_stock(offer):
    preview = storefront.fit_preview(offer, Measurements(chest_cm=92, shoulder_cm=44), "regular")
    assert preview["recommended_size"] == "L"
    rows = preview["size_checks"]
    assert [row["size"] for row in rows] == ["M", "L", "XL"]
    assert [row["fit_check"]["status"] for row in rows] == ["fail", "pass", "pass"]
    assert [row["recommended"] for row in rows] == [False, True, False]
    assert rows[0]["fit_check"]["numbers"]["need_chest_cm"] == 100
    assert rows[1]["fit_check"]["numbers"] == {"size": "L", "need_chest_cm": 100, "row_chest_cm": 102}
    assert rows[0]["stock"]["status"] == "pass"
    assert rows[0]["stock"]["numbers"] == {"size": "M", "stock": 4}


def test_fit_preview_explains_slim_xl_fit_despite_sold_out_stock():
    offer = MockMarketplaceAdapter().get_offer("moc-slim-trang", date(2026, 12, 4))
    preview = storefront.fit_preview(offer, Measurements(chest_cm=92, shoulder_cm=44), "regular")
    rows = {row["size"]: row for row in preview["size_checks"]}
    assert preview["recommended_size"] == "XL"
    assert rows["L"]["fit_check"]["status"] == "fail"
    assert rows["XL"]["fit_check"]["numbers"] == {"size": "XL", "need_chest_cm": 100, "row_chest_cm": 104}
    assert rows["XL"]["fit_check"]["status"] == "pass" and rows["XL"]["recommended"] is True
    assert rows["XL"]["stock"]["status"] == "fail"
    assert rows["XL"]["stock"]["numbers"] == {"size": "XL", "stock": 0}


def test_fit_preview_explanation_missing_shoulder_does_not_recommend(offer):
    chart = offer.size_chart.model_copy(update={
        "rows": [row.model_copy(update={"shoulder_cm": None}) for row in offer.size_chart.rows],
    })
    preview = storefront.fit_preview(
        offer.model_copy(update={"size_chart": chart}), Measurements(chest_cm=92, shoulder_cm=44), "regular",
    )
    assert preview["recommended_size"] is None and preview["stock"] is None
    rows = {row["size"]: row for row in preview["size_checks"]}
    assert rows["L"]["fit_check"]["status"] == "unverified"
    assert rows["L"]["fit_check"]["reason"] == "no_size_chart"
    assert rows["L"]["stock"]["status"] == "pass"
    assert not any(row["recommended"] for row in rows.values())


def test_fit_preview_body_chart_explanation_does_not_add_garment_ease(offer):
    chart = offer.size_chart.model_copy(update={"measure_type": "body"})
    preview = storefront.fit_preview(
        offer.model_copy(update={"size_chart": chart}), Measurements(chest_cm=92), "rong",
    )
    assert preview["recommended_size"] == "M"
    assert preview["size_checks"][0]["recommended"] is True
    assert preview["size_checks"][0]["fit_check"]["numbers"] == {
        "size": "M", "need_chest_cm": 92, "row_chest_cm": 96,
    }
    assert all(row["fit_check"]["status"] == "pass" for row in preview["size_checks"])


@pytest.mark.parametrize("missing", [True, False])
def test_fit_preview_without_chart_rows_has_no_size_explanations(offer, missing):
    chart = None if missing else offer.size_chart.model_copy(update={"rows": []})
    preview = storefront.fit_preview(
        offer.model_copy(update={"size_chart": chart}), Measurements(chest_cm=92), "regular",
    )
    assert preview["size_checks"] == [] and preview["recommended_size"] is None
    assert preview["fit_check"]["status"] == "unverified" and preview["stock"] is None


def test_fit_preview_explains_distinct_chart_labels_in_original_order(offer):
    original = {row.size: row for row in offer.size_chart.rows}
    chart = offer.size_chart.model_copy(update={"rows": [original[label] for label in ["XL", "M", "XL", "L"]]})
    preview = storefront.fit_preview(
        offer.model_copy(update={"size_chart": chart}), Measurements(chest_cm=92), "regular",
    )
    assert [row["size"] for row in preview["size_checks"]] == ["XL", "M", "L"]
    assert preview["fit_check"]["status"] == "unverified" and preview["recommended_size"] is None
    assert not any(row["recommended"] for row in preview["size_checks"])


def test_quote_checks_selected_size_and_keeps_an_unknown_fit_unverified(offer):
    body = Measurements(chest_cm=92, shoulder_cm=44)
    assert storefront.quote(offer, "L", None, measurements=body, fit="regular")["can_confirm"] is True
    too_small = storefront.quote(offer, "M", None, measurements=body, fit="regular")
    assert not too_small["can_confirm"] and too_small["checks"][1]["status"] == "fail"
    unknown = offer.model_copy(update={"size_chart": None})
    quote = storefront.quote(unknown, "L", None, measurements=body, fit="regular")
    assert not quote["can_confirm"] and quote["checks"][1]["status"] == "unverified"


def test_optional_shoulder_stays_unverified_when_the_shops_chart_is_missing_it(offer):
    chart = offer.size_chart.model_copy(
        update={"rows": [row.model_copy(update={"shoulder_cm": None}) for row in offer.size_chart.rows]},
    )
    incomplete = offer.model_copy(update={"size_chart": chart})
    body = Measurements(chest_cm=92, shoulder_cm=44)
    preview = storefront.fit_preview(incomplete, body, "regular")
    assert preview["fit_check"]["status"] == "unverified" and preview["recommended_size"] is None
    quote = storefront.quote(incomplete, "L", None, measurements=body, fit="regular")
    assert not quote["can_confirm"] and quote["checks"][1]["status"] == "unverified"
    chest_only = storefront.fit_preview(incomplete, Measurements(chest_cm=92), "regular")
    assert chest_only["recommended_size"] == "L"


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


def test_catalog_product_exposes_existing_trust_evidence_from_full_catalog(offer):
    offers = MockMarketplaceAdapter().list_offers(date(2026, 12, 4))
    medians = trust.category_medians(offers)
    suspicious = next(item for item in offers if item.offer_id == "nghi-van-01-den")
    result = storefront.product(suspicious, medians[suspicious.category])
    assert result["trust"] == trust.check(suspicious, medians[suspicious.category]).model_dump(mode="json")
    assert result["trust"]["status"] == "unverified"
    assert result["trust"]["reason"] == "price_anomaly"
    assert result["trust"]["numbers"]["median_price_vnd"] == medians[suspicious.category]
    assert storefront.product(offer, medians[offer.category])["trust"] is None


def test_catalog_product_does_not_invent_trust_warning_without_evidence(offer):
    unknown = offer.model_copy(update={"price_vnd": 1, "rating": None, "review_count": 0})
    assert storefront.product(unknown)["trust"] is None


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
    assert result["sizing_mode"] == "manual" and result["size"] == "L"
    assert all(item["selected_size"] == "L" and item["fit_check"] is None for item in result["items"])


def test_measurement_comparison_checks_each_shop_size_and_exact_color_stock(offer):
    slim = MockMarketplaceAdapter().get_offer("moc-slim-trang", date(2026, 12, 4))
    body = Measurements(chest_cm=92, shoulder_cm=44)
    result = storefront.compare([offer, slim], None, "total", {}, measurements=body, fit="regular")
    assert result["size"] is None and result["sizing_mode"] == "measurements"
    assert [item["selected_size"] for item in result["items"]] == ["L", "XL"]
    assert all(item["fit_check"]["status"] == "pass" for item in result["items"])
    assert result["items"][1]["stock"]["status"] == "fail"
    assert result["verdict"]["preferred_offer_ids"] == [offer.offer_id]
    stocked = slim.model_copy(update={"stock_by_size": {"L": 0, "XL": 2}, "price_vnd": 350000})
    result = storefront.compare([offer, stocked], None, "total", {}, measurements=body, fit="regular")
    assert result["items"][1]["stock"]["numbers"] == {"size": "XL", "stock": 2}
    assert result["verdict"]["preferred_offer_ids"] == [slim.offer_id]


@pytest.mark.parametrize("chart_update", ["missing", "invalid", "missing_shoulder"])
def test_measurement_comparison_unknown_fit_suppresses_winner(offer, chart_update):
    if chart_update == "missing":
        chart = None
    else:
        field = {"chest_cm": float("inf")} if chart_update == "invalid" else {"shoulder_cm": None}
        chart = offer.size_chart.model_copy(update={
            "rows": [row.model_copy(update=field) for row in offer.size_chart.rows],
        })
    unknown = offer.model_copy(update={"offer_id": "unknown", "size_chart": chart})
    result = storefront.compare(
        [offer, unknown], None, "total", {}, measurements=Measurements(chest_cm=92, shoulder_cm=44), fit="regular",
    )
    assert result["items"][1]["selected_size"] is None
    assert result["items"][1]["fit_check"]["status"] == "unverified"
    assert result["items"][1]["stock"]["status"] == "unverified"
    assert result["verdict"]["status"] == "unverified"
    assert result["verdict"]["preferred_offer_ids"] == []


def test_measurement_comparison_excludes_known_no_fit_and_reports_all_unavailable(offer):
    small_chart = offer.size_chart.model_copy(update={
        "rows": [row.model_copy(update={"chest_cm": 90}) for row in offer.size_chart.rows],
    })
    no_fit = offer.model_copy(update={"offer_id": "small", "size_chart": small_chart})
    result = storefront.compare([no_fit, offer], None, "total", {}, measurements=Measurements(chest_cm=92))
    assert result["items"][0]["fit_check"]["status"] == "fail"
    assert result["verdict"]["preferred_offer_ids"] == [offer.offer_id]
    result = storefront.compare([no_fit], None, "returns", {}, measurements=Measurements(chest_cm=92))
    assert result["verdict"]["status"] == "fail" and result["verdict"]["preferred_offer_ids"] == []


@pytest.mark.parametrize("size,body", [(None, None), ("L", Measurements(chest_cm=92))])
def test_comparison_requires_one_sizing_mode(offer, size, body):
    with pytest.raises(ValueError):
        storefront.compare([offer], size, "total", {}, measurements=body)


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
