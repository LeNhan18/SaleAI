"""Kiểm tra câu tóm tắt của LLM trước khi hiển thị. Kiểm tra bằng code, không bằng LLM."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

_FORBIDDEN = ["chắc chắn vừa", "cam kết", "100% vừa", "rẻ nhất thị trường", "giao chắc chắn", "chắc chắn giao"]

# Model chỉ nhận tổng VND, nhãn size và ngày giao dự kiến.
MONEY_EXPRESSION = re.compile(
    r"(?<![\w.,+−–-])(?P<amount>[0-9]{1,3}(?:[.,][0-9]{3})+|[0-9]+)\s*"
    r"(?:(?P<thousands>nghìn|ngàn|k)(?:\s+(?:vnđ|vnd|đồng))?|vnđ|vnd|đồng|đ|₫)(?!\w)"
)
_NUM_WORD = (
    r"(?:không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|bẩy|tám|chín|mười|mươi|trăm|nghìn|ngàn|triệu|tỷ|tỉ|rưỡi)"
)
_QUANTITY_UNIT = (
    r"(?:đồng|vnd|vnđ|nghìn|ngàn|triệu|tỷ|tỉ|trăm|củ|xu|đô|ngày|hôm|tuần|giờ|phút|tháng|"
    r"cm|mm|kg|mét|kilôgam|chiếc|cái|sản phẩm|phần trăm)"
)
_SPOKEN_QUANTITY = re.compile(rf"\b{_NUM_WORD}\s+{_QUANTITY_UNIT}\b")
_WEEKDAY = re.compile(r"\b(?:thứ\s+(?:hai|ba|tư|năm|sáu|bảy)|chủ nhật)\b")


def _quantities_grounded(text: str, amounts: set[int], sizes: set[str]) -> bool:
    """Chỉ cho phép chữ số ở vị trí của loại dữ kiện tương ứng."""
    for match in MONEY_EXPRESSION.finditer(text):
        if re.search(r"(?:\bâm|[−+-])\s*$", text[:match.start()]):
            return False
        if re.match(r"\s+(?:trăm|nghìn|ngàn|triệu|tỷ|tỉ|rưỡi|đô)\b", text[match.end():]):
            return False
        raw = match["amount"].replace(".", "").replace(",", "")
        scale = 1000 if match["thousands"] else 1
        if int(raw) * scale not in amounts:
            return False
    remaining = MONEY_EXPRESSION.sub(" ", text)
    # Prompt yêu cầu tiền dạng số. Dùng template nếu câu viết cả số và đơn vị bằng chữ.
    if _SPOKEN_QUANTITY.search(_WEEKDAY.sub(" ", remaining)):
        return False
    # Core và judge còn kiểm tra giá trị ngày cũng như các nhãn size.
    remaining = re.sub(r"\b\d{4}-\d{2}-\d{2}\b|\bngày\s+\d{1,2}\b", " ", remaining)
    for size in sizes:
        if any(char.isdigit() for char in size):
            label = re.escape(size.casefold())
            pattern = rf"\b(?:size|cỡ)\s+{label}\b" if size.isdigit() else rf"\b{label}\b"
            remaining = re.sub(pattern, " ", remaining)
    return not re.search(r"\d", remaining)


def numbers_in(text: str) -> set[int]:
    out: set[int] = set()
    for m in re.findall(r"\d[\d.,]*", text):
        digits = re.sub(r"[.,]", "", m)
        if digits.isdigit():
            out.add(int(digits))
    return out


def check(text: str, allowed_numbers: set[int], allowed_sizes: set[str] | None = None, *,
          allowed_dates: set[str] | None = None, allowed_amounts: set[int] | None = None) -> list[str]:
    """Trả danh sách lỗi; rỗng = đạt.

    allowed_numbers: mọi số do core tính (tiền đầy đủ VND, ngày trong tháng, số size dạng số...).
    Số viết tắt kiểu "429 nghìn" được chấp nhận nếu 429_000 có trong allowed_numbers.
    """
    text = unicodedata.normalize("NFKC", text)
    problems: list[str] = []
    expanded = allowed_numbers | {n // 1000 for n in allowed_numbers if n >= 1000 and n % 1000 == 0}
    stray = numbers_in(text) - expanded
    if stray:
        problems.append(f"Số không có nguồn từ core: {sorted(stray)}")
    if allowed_sizes is not None:
        mentioned = re.findall(r"\b(?:size|cỡ)\s+([A-Z0-9]{1,4})\b", text, flags=re.IGNORECASE)
        mentioned += re.findall(r"\b(?:XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|[2-6]XL)\b", text, flags=re.IGNORECASE)
        for size in mentioned:
            if size.casefold() in {"theo", "của", "chưa", "được", "đúng"}:
                continue  # "chọn size theo bảng" không khẳng định một nhãn size.
            if size.upper() not in {s.upper() for s in allowed_sizes}:
                problems.append(f"Size không có nguồn từ core: {size}")
    low = text.lower()
    problems += [f"Cụm từ cấm: '{p}'" for p in _FORBIDDEN if p in low]
    if allowed_amounts is not None and not _quantities_grounded(low, allowed_amounts, allowed_sizes or set()):
        problems.append("Số lượng, đơn vị hoặc số tiền không khớp dữ kiện đã kiểm chứng.")
    if allowed_dates is not None:
        known = {date.fromisoformat(value) for value in allowed_dates}
        for raw in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text):
            if raw not in allowed_dates:
                problems.append("Ngày không có nguồn kiểm chứng.")
        without_iso = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", low)
        if re.search(r"(?<!\d)\d{1,2}[/.-]\d{1,2}(?!\d)|\btháng\s+\d", without_iso):
            problems.append("Ngày không ở dạng ISO đã kiểm chứng.")
        for day in re.findall(r"ngày\s+(\d{1,2})(?!\d)", low):
            if int(day) not in {d.day for d in known}:
                problems.append("Ngày trong tháng không có nguồn kiểm chứng.")
        weekdays = {"hai": 0, "ba": 1, "tư": 2, "năm": 3, "sáu": 4, "bảy": 5, "chủ nhật": 6}
        for mention in re.findall(r"thứ\s+(hai|ba|tư|năm|sáu|bảy)|\b(chủ nhật)\b", low):
            if weekdays[mention[0] or mention[1]] not in {d.weekday() for d in known}:
                problems.append("Thứ giao hàng không có nguồn kiểm chứng.")
    return problems
