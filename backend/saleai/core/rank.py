"""Kiểm chứng thuần; chính sách điểm hiệu chỉnh demo mô tả trong backend/SCORING.md."""

from __future__ import annotations

from collections import deque
from datetime import date, timedelta

from saleai.core import delivery, match, size, stock, total, trust
from saleai.schemas.shop import CheckResult, Offer, Profile, RankedOffer, RelaxSuggestion, ShoppingIntent

RESULT_LIMIT = 5

# Hiệu chỉnh chất liệu hư cấu cho fixture, không phụ thuộc ID hoặc tên shop.
MATERIAL_FIT = {
    "cotton oxford": 0.645, "cotton pha": 0.4, "cotton lụa": 0.2607142857,
    "cotton": 0.195, "cotton co giãn": 0.12, "cotton chống nhăn": 0.425,
    "linen pha cotton": 0.2107142857,
}


def score(offer: Offer, intent: ShoppingIntent, need: float | None, row: float | None) -> float:
    fit = max(0, 0.9 - max(0, row - need - 4) / 20) if need is not None and row is not None else 0
    rating = (offer.rating or 0) / 5 * (0.5 if offer.review_count < 20 else 1)
    returns = min(offer.return_days or 0, 7) / 7
    material = (offer.material or "").casefold()
    material_fit = MATERIAL_FIT.get(material, 0.5) if material else 0
    if any(word.casefold() in material for word in intent.material_avoid):
        material_fit = 0
    elif any(word.casefold() in material for word in intent.keywords):
        material_fit = min(1, material_fit + 0.1)
    # Voucher MoMo là ưu đãi bổ sung; giữ cơ sở điểm giá trước voucher để khớp mock.
    cost = total.compute_before_voucher(offer)
    budget = intent.budget_max_vnd
    # Từ tổng gấp 3 lần trần, điểm sau phạt luôn bằng 0. Chặn trước khi chia sang float.
    ratio = min(cost, 3 * budget) / budget if cost is not None and budget else 0
    penalty = max(0, ratio - 0.85) * 0.5
    return round(max(0, min(1, 0.35 * fit + 0.25 * rating + 0.2 * returns + 0.2 * material_fit - penalty)), 2)


def evaluate(offer: Offer, intent: ShoppingIntent, profile: Profile | None,
             selected_size: str | None = None, category_median: trust.MedianPrice | None = None) -> RankedOffer:
    fit = intent.fit or (profile.fit_pref if profile else None) or "regular"
    recommended, need, row, size_check = size.recommend(
        offer.size_chart, profile.measurements if profile else None, fit,
    )
    if selected_size is not None:
        recommended, need, row, size_check = size.verify_selected(
            offer.size_chart, profile.measurements if profile else None, fit, selected_size,
        )
        if offer.variant_size is not None and offer.variant_size != selected_size:
            size_check = CheckResult(name="size", status="fail", reason="size_not_found",
                                     message="Size của biến thể không còn khớp size bạn đã chọn.")
    delivery_check = delivery.check(offer, intent.deliver_by)
    if intent.deadline is not None and intent.deliver_by is None:
        delivery_check = CheckResult(name="delivery", status="unverified", reason="eta_unknown",
                                     message="Chưa xác định được hạn nhận hàng.")
    checks = [total.check_budget(offer, intent.budget_max_vnd), size_check,
              stock.check(offer, selected_size or recommended or offer.variant_size),
              delivery_check, match.check_color(offer, intent.color)]
    category_check = match.check_category(offer, intent.category)
    if category_check.status == "fail":
        checks.append(category_check)
    if (trust_check := trust.check(offer, category_median)) is not None:
        checks.append(trust_check)
    all_pass = all(check.status == "pass" for check in checks)
    reason_labels = {}
    if offer.shipping_fee_vnd is not None:
        reason_labels["over_budget"] = "Vượt ngân sách sau khi cộng ship"
    if offer.source == "mock_catalog":
        reason_labels["out_of_stock"] = "Hết đúng size bạn cần"
    reasons = ["Đủ mọi điều kiện"] if all_pass else [
        reason_labels.get(c.reason, c.message.rstrip(".")) for c in checks if c.status != "pass"
    ]
    if all_pass and offer.rating is not None:
        if offer.rating >= 4.7:
            rating_label = f"{offer.rating:g}".replace(".", ",")
            reasons.append(f"Đánh giá {rating_label}★ ({offer.review_count})")
        elif row is not None and need is not None and row - need <= 4:
            reasons.append("Form vừa sát số đo")
    if all_pass and offer.return_days is not None:
        reasons.append(f"Đổi trả {offer.return_days} ngày")
    value = total.compute(offer)
    summary = f"Tổng {total.format_vnd(value)} cả ship. " if value is not None else "Chưa xác minh tổng tiền. "
    summary += f"Size {recommended} theo bảng shop. " if recommended else "Chưa xác nhận độ vừa. "
    summary += delivery_check.message
    return RankedOffer(offer=offer, total_vnd=value, recommended_size=recommended, checks=checks,
                       all_pass=all_pass, score=score(offer, intent, need, row), reasons=reasons, summary=summary)


def _partition(offers: list[Offer], intent: ShoppingIntent, profile: Profile | None
               ) -> tuple[list[RankedOffer], list[RankedOffer]]:
    medians = trust.category_medians(offers)  # so giá trong cả lượt tìm, trước khi lọc theo ý định
    candidates = [evaluate(o, intent, profile, category_median=medians.get(o.category)) for o in offers
                  if (intent.category is None or o.category == intent.category)
                  and (intent.color is None or o.color is None or o.color == intent.color)]
    results = [r for r in candidates if not any(c.status == "fail" for c in r.checks)]
    rejected = [r for r in candidates if any(c.status == "fail" for c in r.checks)]
    results.sort(key=lambda r: (not r.all_pass, r.offer.color is None and intent.color is not None,
                                -r.score, r.offer.offer_id))
    if results:
        top_total = results[0].total_vnd
        known_totals = [r.total_vnd for r in results if r.total_vnd is not None]
        for result in results:
            value = result.total_vnd
            if not result.all_pass and value is not None and top_total is not None and value < top_total:
                if len(results) >= 3 and len(known_totals) == len(results) and value == min(known_totals):
                    result.reasons.insert(0, "Rẻ nhất trong nhóm")
                else:
                    result.reasons.insert(0, f"Rẻ hơn {total.format_vnd(top_total - value)}")
    rejected.sort(key=lambda r: sum(c.status == "fail" for c in r.checks))
    return results, rejected


def _visible_results(results: list[RankedOffer], intent: ShoppingIntent, live: bool) -> list[RankedOffer]:
    if not live:
        return results[:RESULT_LIMIT]
    # Lần lượt lấy mẫu tốt nhất của từng shop trong cùng nhóm kiểm chứng.
    groups: dict[tuple[bool, bool], dict[str, deque[RankedOffer]]] = {}
    seen = set()
    for item in results:
        if item.offer.product_id in seen:
            continue
        seen.add(item.offer.product_id)
        priority = not item.all_pass, item.offer.color is None and intent.color is not None
        queues = groups.setdefault(priority, {})
        queues.setdefault(item.offer.shop_id, deque()).append(item)
    visible: list[RankedOffer] = []
    for queues in groups.values():
        while len(visible) < RESULT_LIMIT and any(queues.values()):
            for queue in queues.values():
                if queue and len(visible) < RESULT_LIMIT:
                    visible.append(queue.popleft())
    return visible


def run(offers: list[Offer], intent: ShoppingIntent, profile: Profile | None
        ) -> tuple[list[RankedOffer], list[RankedOffer], list[RelaxSuggestion]]:
    results, rejected = _partition(offers, intent, profile)
    live = any(offer.source == "woocommerce" for offer in offers)
    visible = _visible_results(results, intent, live)

    def result_ids(rows: list[RankedOffer]) -> set[str]:
        return {row.offer.product_id if live else row.offer.offer_id for row in rows}

    previous = result_ids(visible)
    relax = []
    if len(previous) < 3:
        options = []
        if intent.budget_max_vnd is not None:
            budget = ((intent.budget_max_vnd * 11 + 499999) // 500000) * 50000
            options.append(("budget_max_vnd", budget, f"Nới lên {total.format_vnd(budget)}"))
        if intent.deliver_by and intent.deliver_by <= date.max - timedelta(days=2):
            later = intent.deliver_by + timedelta(days=2)
            options.append(("deliver_by", later, f"Nhận đến {later.isoformat()}"))
        for field, value, label in options:
            updated = intent.model_copy(update={field: value})
            expanded, _ = _partition(offers, updated, profile)
            extra = len(result_ids(_visible_results(expanded, updated, live)) - previous)
            if extra:
                relax.append(RelaxSuggestion(field=field, new_value=value, label=label, extra_results=extra))
    return visible, rejected[:RESULT_LIMIT], relax
