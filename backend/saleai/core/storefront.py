"""Phiếu mua mô phỏng, dùng cùng dữ kiện và checks với SaleAI."""

from saleai.core import rank, stock, total
from saleai.schemas.shop import Offer, ShoppingIntent


def product(offer: Offer) -> dict:
    data = offer.model_dump(mode="json")
    data["sizes"] = list(dict.fromkeys([
        *(offer.stock_by_size or {}),
        *((row.size for row in offer.size_chart.rows) if offer.size_chart else ()),
    ]))
    data["total_vnd"] = total.compute(offer)
    return data


def quote(offer: Offer, selected_size: str, budget: int | None) -> dict:
    result = rank.evaluate(offer, ShoppingIntent(budget_max_vnd=budget), None, selected_size)
    inventory = stock.check(offer, selected_size)
    ready = result.total_vnd is not None and inventory.status == "pass" and not any(
        check.status == "fail" for check in result.checks
    )
    return {
        "simulated": True,
        "offer_id": offer.offer_id,
        "selected_size": selected_size,
        "price_vnd": offer.price_vnd,
        "shipping_fee_vnd": offer.shipping_fee_vnd,
        "verified_discount_vnd": offer.verified_discount_vnd,
        "momo_voucher_vnd": offer.momo_voucher_vnd,
        "total_vnd": result.total_vnd,
        "checks": [check.model_dump(mode="json") for check in result.checks],
        "can_confirm": ready,
        "notice": "Đơn mô phỏng, không thanh toán, không giữ hàng. Chưa xác nhận độ vừa khi chưa có số đo.",
    }
