from saleai.core.total import format_vnd
from saleai.schemas.shop import CheckResult, FieldChange, RankedOffer


def compare(before: RankedOffer | None, after: RankedOffer, size: str | None) -> list[FieldChange]:
    if before is None:
        return []
    changes = []
    for field in ["price_vnd", "shipping_fee_vnd", "momo_voucher_vnd"]:
        old, new = getattr(before.offer, field), getattr(after.offer, field)
        if old != new:
            changes.append(FieldChange(field=field, before=old, after=new))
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


def describe_changes(result: RankedOffer, changes: list[FieldChange]) -> RankedOffer:
    if result.all_pass:
        for change in changes:
            if change.field == "price_vnd" and change.after is not None and change.before is not None:
                increase = change.after - change.before
                if increase > 0:
                    return result.model_copy(update={"reasons": ["Đủ mọi điều kiện",
                                                                f"Giá vừa tăng {format_vnd(increase)}"]})
    return result


def stale(result: RankedOffer) -> RankedOffer:
    reasons = {"budget": "ok", "stock": "stock_unknown", "delivery": "eta_unknown", "size": "no_size_chart"}
    checks = [CheckResult(name=c.name, status="unverified", reason=reasons[c.name],
                          message="Chưa kiểm tra lại được dữ kiện của shop.", numbers=c.numbers)
              if c.name in reasons else c.model_copy(deep=True) for c in result.checks]
    return result.model_copy(update={"checks": checks, "all_pass": False,
                                    "reasons": ["Chưa kiểm tra lại được dữ kiện của shop."],
                                    "summary": "Dữ liệu lần trước; chưa xác minh lại giá, size, tồn kho và ngày giao."},
                             deep=True)
