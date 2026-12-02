"""Phiếu mua mô phỏng, dùng cùng dữ kiện và checks với SaleAI."""

import hashlib
import json
from typing import Literal

from saleai.core import rank, size, stock, total, trust
from saleai.schemas.shop import CheckResult, Fit, Measurements, Offer, ShoppingIntent

ComparePriority = Literal["total", "returns", "delivery"]
FIT_CATEGORIES = {"ao_so_mi", "ao_thun"}
QUOTE_PRICE_FIELDS = (
    "price_vnd", "shipping_fee_vnd", "applied_verified_discount_vnd", "applied_momo_voucher_vnd", "total_vnd",
)
COMPARE_CRITERIA = {
    "total": "tổng cả ship thấp nhất",
    "returns": "thời hạn đổi trả dài nhất",
    "delivery": "mốc giao muộn nhất sớm nhất",
}


def sizes(offer: Offer) -> list[str]:
    return list(dict.fromkeys([
        *(offer.stock_by_size or {}),
        *((row.size for row in offer.size_chart.rows) if offer.size_chart else ()),
    ]))


def product(offer: Offer, category_median: trust.MedianPrice | None = None) -> dict:
    data = offer.model_dump(mode="json")
    data["sizes"] = sizes(offer)
    data["total_vnd"] = total.compute(offer)
    warning = trust.check(offer, category_median)
    data["trust"] = warning.model_dump(mode="json") if warning is not None else None
    return data


def _price_fields(offer: Offer) -> dict[str, int | None]:
    applied = total.breakdown(offer)
    return {
        "price_vnd": offer.price_vnd,
        "shipping_fee_vnd": offer.shipping_fee_vnd,
        "verified_discount_vnd": offer.verified_discount_vnd,
        "momo_voucher_vnd": offer.momo_voucher_vnd,
        "applied_verified_discount_vnd": applied.verified_discount_vnd if applied is not None else None,
        "applied_momo_voucher_vnd": applied.momo_voucher_vnd if applied is not None else None,
        "total_vnd": applied.total_vnd if applied is not None else None,
    }


def _require_shoulder(
    offer: Offer, chosen: str, measurements: Measurements, check: CheckResult,
) -> CheckResult:
    if measurements.shoulder_cm is not None and check.status == "pass" and offer.size_chart is not None:
        if any(row.size == chosen and row.shoulder_cm is None for row in offer.size_chart.rows):
            return CheckResult(
                name="size", status="unverified", reason="no_size_chart",
                message="Bảng size chưa có số đo vai của size này.",
            )
    return check


def quote(
    offer: Offer, selected_size: str, budget: int | None, category_median: trust.MedianPrice | None = None,
    *, measurements: Measurements | None = None, fit: Fit | None = None,
) -> dict:
    result = rank.evaluate(offer, ShoppingIntent(budget_max_vnd=budget), None, selected_size, category_median)
    checks = result.checks
    fit_check = next(check for check in checks if check.name == "size")
    if measurements is not None and fit_check.status != "fail":
        _, _, _, fit_check = size.verify_selected(offer.size_chart, measurements, fit, selected_size)
        fit_check = _require_shoulder(offer, selected_size, measurements, fit_check)
        checks = [fit_check if check.name == "size" else check for check in checks]
    fit_verified = measurements is None or fit_check.status == "pass"
    inventory = next(check for check in checks if check.name == "stock")
    ready = result.total_vnd is not None and inventory.status == "pass" and not any(
        check.status == "fail" for check in checks
    ) and fit_verified
    notice = "Đơn mô phỏng, không thanh toán, không giữ hàng."
    if measurements is None:
        notice += " Chưa xác nhận độ vừa khi chưa có số đo."
    prices = _price_fields(offer)
    # Chỉ dùng các khoản hiển thị trên phiếu. Số đo và thời điểm đọc catalog không tham gia.
    terms = (offer.offer_id, selected_size, *(prices[key] for key in QUOTE_PRICE_FIELDS))
    price_fingerprint = hashlib.sha256(json.dumps(terms, separators=(",", ":")).encode()).hexdigest()
    return {
        "simulated": True,
        "offer_id": offer.offer_id,
        "selected_size": selected_size,
        **prices,
        "price_fingerprint": price_fingerprint,
        "checks": [check.model_dump(mode="json") for check in checks],
        "can_confirm": ready,
        "notice": notice,
    }


def fit_preview(offer: Offer, measurements: Measurements, fit: Fit) -> dict:
    recommended, _, _, fit_check = size.recommend(offer.size_chart, measurements, fit)
    if recommended is not None:
        fit_check = _require_shoulder(offer, recommended, measurements, fit_check)
        if fit_check.status != "pass":
            recommended = None
    inventory = stock.check(offer, recommended) if recommended is not None else None
    size_checks = []
    if offer.size_chart is not None:
        for label in dict.fromkeys(row.size for row in offer.size_chart.rows):
            _, _, _, row_fit = size.verify_selected(offer.size_chart, measurements, fit, label)
            row_fit = _require_shoulder(offer, label, measurements, row_fit)
            size_checks.append({
                "size": label,
                "fit_check": row_fit.model_dump(mode="json"),
                "stock": stock.check(offer, label).model_dump(mode="json"),
                "recommended": label == recommended and row_fit.status == "pass",
            })
    return {
        "recommended_size": recommended,
        "fit_check": fit_check.model_dump(mode="json"),
        "stock": inventory.model_dump(mode="json") if inventory is not None else None,
        "size_checks": size_checks,
    }


def compare(
    offers: list[Offer], selected_size: str | None, priority: ComparePriority, medians: dict[str, trust.MedianPrice],
    *, measurements: Measurements | None = None, fit: Fit | None = None,
) -> dict:
    """So size thủ công hoặc size riêng từng shop; thiếu dữ kiện thì không chọn mẫu tốt nhất."""
    if (selected_size is None) == (measurements is None):
        raise ValueError("Chọn size thủ công hoặc số đo, không dùng đồng thời.")
    if measurements is not None and any(offer.category not in FIT_CATEGORIES for offer in offers):
        raise ValueError("Thử size theo vòng ngực chỉ áp dụng cho sơ mi và áo thun.")
    items = []
    eligible = []
    incomplete = False
    for offer in offers:
        fit_check = None
        chosen = selected_size
        if measurements is not None:
            preview = fit_preview(offer, measurements, fit or "regular")
            chosen = preview["recommended_size"]
            fit_check = preview["fit_check"]
        inventory = stock.check(offer, chosen)
        warning = trust.check(offer, medians.get(offer.category))
        prices = _price_fields(offer)
        amount = prices["total_vnd"]
        eta_from, eta_to = offer.eta_from, offer.eta_to
        if eta_from and eta_to and eta_from > eta_to:
            eta_from = eta_to = None
        items.append({
            "offer_id": offer.offer_id,
            "title": offer.title,
            "color_label": offer.color_label,
            "shop_name": offer.shop_name,
            "selected_size": chosen,
            "fit_check": fit_check,
            **prices,
            "return_days": offer.return_days,
            "eta_from": eta_from.isoformat() if eta_from else None,
            "eta_to": eta_to.isoformat() if eta_to else None,
            "stock": inventory.model_dump(mode="json"),
            "trust": warning.model_dump(mode="json") if warning else None,
        })
        if inventory.status == "fail" or fit_check is not None and fit_check["status"] == "fail":
            continue
        values = {
            "total": amount, "returns": offer.return_days,
            "delivery": eta_to.toordinal() if eta_from and eta_to else None,
        }
        value = values[priority]
        if (inventory.status == "unverified" or warning or amount is None or value is None
                or fit_check is not None and fit_check["status"] == "unverified"):
            incomplete = True
        else:
            eligible.append((offer.offer_id, value))

    preferred = []
    if incomplete:
        status = "unverified"
        message = "Chưa đủ dữ kiện để chọn theo tiêu chí này. Xem các mục chưa xác minh bên dưới."
    elif not eligible:
        status = "fail"
        message = (
            "Các lựa chọn đều không có size phù hợp còn hàng."
            if measurements is not None else f"Các lựa chọn đều hết size {selected_size}."
        )
    else:
        status = "pass"
        optimum = max if priority == "returns" else min
        best = optimum(value for _, value in eligible)
        preferred = [offer_id for offer_id, value in eligible if value == best]
        criterion = COMPARE_CRITERIA[priority]
        candidates = "có size phù hợp còn hàng" if measurements is not None else f"còn size {selected_size}"
        message = f"Trong các lựa chọn {candidates}, sản phẩm được đánh dấu có {criterion}."
    return {"simulated": True, "size": selected_size,
            "sizing_mode": "measurements" if measurements is not None else "manual",
            "priority": priority, "items": items,
            "verdict": {"status": status, "preferred_offer_ids": preferred, "message": message}}
