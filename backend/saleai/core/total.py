from dataclasses import dataclass

from saleai.schemas.shop import CheckResult, Offer


@dataclass(frozen=True)
class PriceBreakdown:
    gross_vnd: int
    verified_discount_vnd: int
    momo_voucher_vnd: int

    @property
    def before_voucher_vnd(self) -> int:
        return self.gross_vnd - self.verified_discount_vnd

    @property
    def total_vnd(self) -> int:
        return self.before_voucher_vnd - self.momo_voucher_vnd


def format_vnd(value: int) -> str:
    return f"{value:,}".replace(",", ".") + "đ"


def breakdown(offer: Offer) -> PriceBreakdown | None:
    if offer.shipping_fee_vnd is None:
        return None
    gross = offer.price_vnd + offer.shipping_fee_vnd
    discount = min(offer.verified_discount_vnd, gross)
    return PriceBreakdown(gross, discount, min(offer.momo_voucher_vnd, gross - discount))


def compute_before_voucher(offer: Offer) -> int | None:
    applied = breakdown(offer)
    return applied.before_voucher_vnd if applied is not None else None


def compute(offer: Offer) -> int | None:
    applied = breakdown(offer)
    return applied.total_vnd if applied is not None else None


def check_budget(offer: Offer, budget_max_vnd: int | None) -> CheckResult:
    applied = breakdown(offer)
    numbers = {"total_vnd": applied.total_vnd if applied is not None else None, "budget_max_vnd": budget_max_vnd}
    if budget_max_vnd is None:
        return CheckResult(name="budget", status="unverified", reason="no_budget",
                           message="Chưa có trần ngân sách.", numbers=numbers)
    if applied is None:
        if offer.source == "woocommerce" and offer.price_vnd > budget_max_vnd:
            return CheckResult(name="budget", status="fail", reason="over_budget", numbers=numbers,
                               message="Riêng giá sản phẩm đã vượt ngân sách, chưa tính phí giao hàng.")
        return CheckResult(name="budget", status="unverified", reason="ok",
                           message="Chưa xác minh phí giao hàng và tổng tiền.", numbers=numbers)
    total = applied.total_vnd
    passed = total <= budget_max_vnd
    relation = "trong" if passed else "vượt"
    message = f"Tổng {format_vnd(total)}, {relation} ngân sách {format_vnd(budget_max_vnd)}"
    if offer.momo_voucher_vnd or offer.verified_discount_vnd:
        terms = f"{format_vnd(offer.price_vnd)} + ship {format_vnd(offer.shipping_fee_vnd)}"
        if offer.verified_discount_vnd:
            terms += f" − giảm giá {format_vnd(applied.verified_discount_vnd)}"
        if offer.momo_voucher_vnd:
            terms += f" − voucher MoMo {format_vnd(applied.momo_voucher_vnd)}"
        terms += f" = {format_vnd(total)}"
        if (applied.verified_discount_vnd, applied.momo_voucher_vnd) != (
            offer.verified_discount_vnd, offer.momo_voucher_vnd,
        ):
            terms += " (ưu đãi áp dụng tối đa bằng số phải trả)"
        message = f"{terms}, {relation} ngân sách {format_vnd(budget_max_vnd)}"
    return CheckResult(name="budget", status="pass" if passed else "fail",
                       reason="ok" if passed else "over_budget", message=message, numbers=numbers)
