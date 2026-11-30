"""Chỉ chuyển dữ kiện đã kiểm chứng thành whitelist cho lời tóm tắt."""

import re
from datetime import date, timedelta

from saleai.ai.judge import check
from saleai.schemas.shop import RankedOffer


def facts(result: RankedOffer) -> tuple[dict, set[int], set[str]]:
    size_pass = any(c.name == "size" and c.status == "pass" for c in result.checks)
    size = result.recommended_size if size_pass else None
    data = {
        "total_vnd": result.total_vnd,
        "recommended_size": size,
        "eta_from": result.offer.eta_from.isoformat() if result.offer.eta_from else None,
        "eta_to": result.offer.eta_to.isoformat() if result.offer.eta_to else None,
        "checks": {c.name: c.status for c in result.checks},
    }
    numbers = {result.total_vnd} if result.total_vnd is not None else set()
    for day in [result.offer.eta_from, result.offer.eta_to]:
        if day:
            numbers.update([day.year, day.month, day.day])
    if size and size.isdigit():
        numbers.add(int(size))
    return data, numbers, {size} if size else set()


def acceptable(text: str, result: RankedOffer, numbers: set[int], sizes: set[str]) -> bool:
    if not text.strip() or len(text) > 500 or check(text, numbers, sizes):
        return False
    # Với rủi ro/thiếu dữ kiện, template đã kiểm chứng giữ nguyên lời cảnh báo.
    if not result.all_pass:
        return False
    for amount, unit in re.findall(r"(\d[\d.,]*)\s*(đồng|đ|vnd|nghìn|ngàn|k)(?!\w)", text.casefold()):
        value = int(re.sub(r"[.,]", "", amount))
        if unit in {"nghìn", "ngàn", "k"}:
            value *= 1000
        if value != result.total_vnd:
            return False
    lower, upper = result.offer.eta_from, result.offer.eta_to
    # Prompt chỉ cho ISO; dạng ngày khác phải fallback thay vì ghép các số rời.
    without_iso = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", text.casefold())
    if re.search(r"(?<!\d)\d{1,2}[/.-]\d{1,2}(?!\d)|\btháng\s+\d", without_iso):
        return False
    for raw in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text):
        try:
            mentioned_date = date.fromisoformat(raw)
        except ValueError:
            return False
        if lower is None or upper is None or not lower <= mentioned_date <= upper:
            return False
    for raw in re.findall(r"ngày\s+(\d{1,2})(?!\d)", text.casefold()):
        if lower is None or upper is None:
            return False
        days = {(lower + timedelta(days=i)).day for i in range(min((upper - lower).days + 1, 62))}
        if int(raw) not in days:
            return False
    weekdays = {"hai": 0, "ba": 1, "tư": 2, "năm": 3, "sáu": 4, "bảy": 5, "chủ nhật": 6}
    actual = set()
    if result.offer.eta_from and result.offer.eta_to:
        span = (result.offer.eta_to - result.offer.eta_from).days
        actual = {(result.offer.eta_from + timedelta(days=i)).weekday() for i in range(min(span + 1, 7))}
    for mention in re.findall(r"thứ\s+(hai|ba|tư|năm|sáu|bảy)|\b(chủ nhật)\b", text.casefold()):
        if weekdays[mention[0] or mention[1]] not in actual:
            return False
    return True
