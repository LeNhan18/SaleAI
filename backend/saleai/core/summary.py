"""Chỉ chuyển dữ kiện đã kiểm chứng thành whitelist cho lời tóm tắt."""

import re
import unicodedata

from saleai.ai.judge import MONEY_EXPRESSION, check, numbers_in
from saleai.schemas.shop import RankedOffer

_SHIPPING_TOTAL = r"(?:cả ship|(?:đã )?(?:bao )?gồm (?:ship|phí (?:giao hàng|vận chuyển)))"
_TOTAL_CLAIMS = (
    re.compile(rf"(?:mua sắm với )?tổng(?: tiền| chi phí)?(?: là)? {MONEY_EXPRESSION.pattern}(?: {_SHIPPING_TOTAL})?"),
    re.compile(rf"(?:giá )?{MONEY_EXPRESSION.pattern} {_SHIPPING_TOTAL}"),
)
_CLAUSE_BREAK = re.compile(r"(?:[,;](?!\d)|\.(?=\s|$))\s*")


def facts(result: RankedOffer) -> tuple[dict, set[int], set[str]]:
    size_pass = any(c.name == "size" and c.status == "pass" for c in result.checks)
    size = result.recommended_size if size_pass else None
    lower, upper = result.offer.eta_from, result.offer.eta_to
    if lower is None or upper is None or lower > upper:
        lower = upper = None
    data = {
        "total_vnd": result.total_vnd,
        "recommended_size": size,
        "eta_from": lower.isoformat() if lower else None,
        "eta_to": upper.isoformat() if upper else None,
        "checks": {c.name: c.status for c in result.checks},
    }
    numbers = {result.total_vnd} if result.total_vnd is not None else set()
    for day in (lower, upper):
        if day:
            numbers.update([day.year, day.month, day.day])
    if size:
        numbers.update(numbers_in(size))
    return data, numbers, {size} if size else set()


def acceptable(text: str, result: RankedOffer, numbers: set[int], sizes: set[str]) -> bool:
    if not text.strip() or len(text) > 500:
        return False
    # Với rủi ro/thiếu dữ kiện, template đã kiểm chứng giữ nguyên lời cảnh báo.
    if not result.all_pass:
        return False
    text = unicodedata.normalize("NFKC", text)
    amounts = {result.total_vnd} if result.total_vnd is not None else set()
    if check(text, numbers, sizes, allowed_amounts=amounts):
        return False
    plain = " ".join(text.casefold().split())
    claims = [clause for part in _CLAUSE_BREAK.split(plain) if (clause := part.strip())]
    return bool(claims) and all(_grounded_clause(clause, result, sizes) for clause in claims)


def _grounded_clause(clause: str, result: RankedOffer, sizes: set[str]) -> bool:
    if result.total_vnd is not None and any(pattern.fullmatch(clause) for pattern in _TOTAL_CLAIMS):
        return True
    for size in sizes:
        label = re.escape(size.casefold())
        if re.fullmatch(rf"(?:chọn |gợi ý )?(?:size|cỡ|kích thước khuyến nghị) {label}(?: theo bảng shop)?", clause):
            return True
    lower, upper = result.offer.eta_from, result.offer.eta_to
    if lower is None or upper is None or lower > upper:
        return False
    date_range = str(lower) if lower == upper else f"từ {lower} đến {upper}"
    return clause in {
        f"dự kiến giao {date_range}", f"dự kiến giao hàng {date_range}",
        f"eta {date_range}", f"ngày giao dự kiến {date_range}",
    }
