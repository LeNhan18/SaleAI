"""Kiểm tra câu tóm tắt của LLM trước khi hiển thị. Kiểm tra bằng code, không bằng LLM."""

from __future__ import annotations

import re

_FORBIDDEN = ["chắc chắn vừa", "cam kết", "100% vừa", "rẻ nhất thị trường", "giao chắc chắn"]


def numbers_in(text: str) -> set[int]:
    out: set[int] = set()
    for m in re.findall(r"\d[\d.,]*", text):
        digits = re.sub(r"[.,]", "", m)
        if digits.isdigit():
            out.add(int(digits))
    return out


def check(text: str, allowed_numbers: set[int], allowed_sizes: set[str] | None = None) -> list[str]:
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
        mentioned += re.findall(r"\b(?:XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|[2-6]XL)\b", text)
        for size in mentioned:
            if size.upper() not in {s.upper() for s in allowed_sizes}:
                problems.append(f"Size không có nguồn từ core: {size}")
    low = text.lower()
    problems += [f"Cụm từ cấm: '{p}'" for p in _FORBIDDEN if p in low]
    return problems
