"""Kiểm tra câu tóm tắt của LLM trước khi hiển thị. Kiểm tra bằng code, không bằng LLM."""

from __future__ import annotations

import re
from datetime import date

_FORBIDDEN = ["chắc chắn vừa", "cam kết", "100% vừa", "rẻ nhất thị trường", "giao chắc chắn", "chắc chắn giao"]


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
    if allowed_amounts is not None:
        for amount, unit in re.findall(r"(\d[\d.,]*)\s*(đồng|đ|vnd|nghìn|ngàn|k)(?!\w)", low):
            value = int(re.sub(r"[.,]", "", amount)) * (1000 if unit in {"nghìn", "ngàn", "k"} else 1)
            if value not in allowed_amounts:
                problems.append("Số tiền không có nguồn kiểm chứng.")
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
