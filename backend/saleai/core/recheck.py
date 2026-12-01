from datetime import date

from saleai.core.total import format_vnd
from saleai.schemas.shop import CheckResult, FieldChange, RankedOffer

OFFER_FIELDS = (
    "price_vnd", "shipping_fee_vnd", "momo_voucher_vnd", "verified_discount_vnd", "eta_from", "eta_to", "return_days",
)


def _field_value(value: int | date | None) -> int | str | None:
    return value.isoformat() if isinstance(value, date) else value


def compare(before: RankedOffer | None, after: RankedOffer, size: str | None) -> list[FieldChange]:
    if before is None:
        return []
    changes = []
    for field in OFFER_FIELDS:
        old, new = getattr(before.offer, field), getattr(after.offer, field)
        if old != new:
            changes.append(FieldChange(field=field, before=_field_value(old), after=_field_value(new)))
    selected = size or after.recommended_size or after.offer.variant_size
    old = (before.offer.stock_by_size or {}).get(selected)
    new = (after.offer.stock_by_size or {}).get(selected)
    if old != new:
        changes.append(FieldChange(field=f"stock_by_size.{selected}", before=old, after=new))
    elif before.offer.in_stock != after.offer.in_stock:
        labels = {True: "Còn hàng", False: "Hết hàng", None: None}
        changes.append(FieldChange(field="in_stock", before=labels[before.offer.in_stock],
                                   after=labels[after.offer.in_stock]))
    return changes


def status(result: RankedOffer, changes: list[FieldChange]) -> str:
    if any(check.status == "fail" for check in result.checks):
        return "no_longer_fits"
    return "changed" if changes else "unchanged"


def can_prepare(result: RankedOffer, recheck_status: str) -> bool:
    return (
        recheck_status in {"unchanged", "changed"}
        and result.offer.source == "mock_catalog"
        and result.total_vnd is not None
        and not any(check.status == "fail" for check in result.checks)
        and any(check.name == "stock" and check.status == "pass" for check in result.checks)
    )


def describe_changes(result: RankedOffer, changes: list[FieldChange]) -> RankedOffer:
    if result.all_pass:
        for change in changes:
            if change.field == "price_vnd" and change.after is not None and change.before is not None:
                increase = change.after - change.before
                if increase > 0:
                    return result.model_copy(update={"reasons": ["Đủ mọi điều kiện",
                                                                f"Giá vừa tăng {format_vnd(increase)}"]})
    return result


def stale(result: RankedOffer, requested_size: str | None = None) -> RankedOffer:
    reasons = {"budget": "ok", "stock": "stock_unknown", "delivery": "eta_unknown", "size": "no_size_chart"}
    checks = []
    recommendation = result.recommended_size
    if requested_size is not None and requested_size != recommendation:
        recommendation = None
    for check in result.checks:
        if check.name not in reasons:
            checks.append(check)
            continue
        numbers = check.numbers
        if check.name in {"size", "stock"} and requested_size is not None and requested_size != numbers.get("size"):
            numbers = {"size": requested_size, "stock": None} if check.name == "stock" else {"size": requested_size}
        checks.append(CheckResult(name=check.name, status="unverified", reason=reasons[check.name],
                                  message="Chưa kiểm tra lại được dữ kiện của shop.", numbers=numbers))
    return result.model_copy(update={"checks": checks, "all_pass": False,
                                    "recommended_size": recommendation,
                                    "reasons": ["Chưa kiểm tra lại được dữ kiện của shop."],
                                    "summary": "Dữ liệu lần trước; chưa xác minh lại giá, size, tồn kho và ngày giao."},
                             deep=True)
