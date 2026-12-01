from saleai.schemas.shop import CheckResult, Offer


def format_vnd(value: int) -> str:
    return f"{value:,}".replace(",", ".") + "đ"


def compute_before_voucher(offer: Offer) -> int | None:
    if offer.shipping_fee_vnd is None:
        return None
    return max(0, offer.price_vnd + offer.shipping_fee_vnd - offer.verified_discount_vnd)


def compute(offer: Offer) -> int | None:
    before = compute_before_voucher(offer)
    return max(0, before - offer.momo_voucher_vnd) if before is not None else None


def check_budget(offer: Offer, budget_max_vnd: int | None) -> CheckResult:
    total = compute(offer)
    numbers = {"total_vnd": total, "budget_max_vnd": budget_max_vnd}
    if budget_max_vnd is None:
        return CheckResult(name="budget", status="unverified", reason="no_budget",
                           message="Chưa có trần ngân sách.", numbers=numbers)
    if total is None:
        if offer.source == "woocommerce" and offer.price_vnd > budget_max_vnd:
            return CheckResult(name="budget", status="fail", reason="over_budget", numbers=numbers,
                               message="Riêng giá sản phẩm đã vượt ngân sách, chưa tính phí giao hàng.")
        return CheckResult(name="budget", status="unverified", reason="ok",
                           message="Chưa xác minh phí giao hàng và tổng tiền.", numbers=numbers)
    passed = total <= budget_max_vnd
    relation = "trong" if passed else "vượt"
    message = f"Tổng {format_vnd(total)}, {relation} ngân sách {format_vnd(budget_max_vnd)}"
    if offer.momo_voucher_vnd:
        terms = f"{format_vnd(offer.price_vnd)} + ship {format_vnd(offer.shipping_fee_vnd)}"
        if offer.verified_discount_vnd:
            terms += f" − giảm giá {format_vnd(offer.verified_discount_vnd)}"
        terms += f" − voucher MoMo {format_vnd(offer.momo_voucher_vnd)} = {format_vnd(total)}"
        message = f"{terms}, {relation} ngân sách {format_vnd(budget_max_vnd)}"
    return CheckResult(name="budget", status="pass" if passed else "fail",
                       reason="ok" if passed else "over_budget", message=message, numbers=numbers)
