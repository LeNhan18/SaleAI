"""Ghép hai món trên catalog mô phỏng, mỗi món một đơn và một phí giao riêng."""

from itertools import product
from typing import Literal

from pydantic import BaseModel

from saleai.core import stock, total, trust
from saleai.schemas.shop import Offer


class OutfitItem(BaseModel):
    offer_id: str
    title: str
    color_label: str
    shop_name: str
    size: str
    price_vnd: int
    shipping_fee_vnd: int
    verified_discount_vnd: int
    subtotal_vnd: int
    trust_warning: str | None


class OutfitPlan(BaseModel):
    budget_status: Literal["pass", "fail", "unverified"]
    budget_max_vnd: int
    total_vnd: int | None = None
    remaining_vnd: int | None = None
    over_budget_vnd: int | None = None
    items: list[OutfitItem]
    message: str


def _available(
    offers: list[Offer], category: str, size: str, medians: dict[str, trust.MedianPrice],
) -> list[OutfitItem]:
    items = []
    for offer in offers:
        if offer.category != category or stock.check(offer, size).status != "pass":
            continue
        applied = total.breakdown(offer)
        if applied is None or offer.shipping_fee_vnd is None:
            continue
        warning = trust.check(offer, medians.get(category))
        items.append(OutfitItem(
            offer_id=offer.offer_id, title=offer.title, color_label=offer.color_label, shop_name=offer.shop_name,
            size=size, price_vnd=offer.price_vnd, shipping_fee_vnd=offer.shipping_fee_vnd,
            verified_discount_vnd=applied.verified_discount_vnd, subtotal_vnd=applied.before_voucher_vnd,
            trust_warning=warning.message if warning else None,
        ))
    return items


def plan(offers: list[Offer], top: str, top_size: str, bottom: str, bottom_size: str, budget: int) -> OutfitPlan:
    medians = trust.category_medians(offers)
    tops = _available(offers, top, top_size, medians)
    bottoms = _available(offers, bottom, bottom_size, medians)
    if not tops or not bottoms:
        missing = "áo và quần" if not tops and not bottoms else "áo" if not tops else "quần"
        return OutfitPlan(budget_status="unverified", budget_max_vnd=budget, items=[],
                         message=f"Chưa tìm được {missing} có đủ giá, phí giao và tồn kho cho size đã chọn.")

    def priority(pair: tuple[OutfitItem, OutfitItem]) -> tuple:
        shirt, pants = pair
        amount = shirt.subtotal_vnd + pants.subtotal_vnd
        warnings = sum(item.trust_warning is not None for item in pair)
        # Trong ngân sách, ưu tiên ít cảnh báo rồi mới đến giá. Ngoài ngân sách, tìm mức vượt thấp nhất.
        return (amount > budget, warnings if amount <= budget else 0, amount, warnings, shirt.offer_id, pants.offer_id)

    pair = min(product(tops, bottoms), key=priority)
    amount = sum(item.subtotal_vnd for item in pair)
    within = amount <= budget
    return OutfitPlan(
        budget_status="pass" if within else "fail", budget_max_vnd=budget, total_vnd=amount,
        remaining_vnd=budget - amount if within else None, over_budget_vnd=None if within else amount - budget,
        items=list(pair), message="Bộ này trong ngân sách." if within else
        "Bộ có tổng thấp nhất trong các món đã kiểm đủ vẫn vượt ngân sách.",
    )
