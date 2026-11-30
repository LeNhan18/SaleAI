from collections.abc import Mapping, Sequence
from math import fsum, hypot, isfinite

from saleai.schemas.shop import Category, CheckResult, Color, Offer

SEMANTIC_THRESHOLD = 0.6


def exact_keyword(keyword: str, text: str) -> bool:
    return bool(keyword.strip()) and keyword.strip().casefold() in text.casefold()


def cosine(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) != len(right) or not left:
        return None
    if not all(isfinite(value) for value in [*left, *right]):
        return None
    norm_left, norm_right = hypot(*left), hypot(*right)
    if not norm_left or not norm_right or not isfinite(norm_left + norm_right):
        return None
    value = fsum((a / norm_left) * (b / norm_right) for a, b in zip(left, right, strict=True))
    return min(1.0, max(-1.0, value))


def semantic_reasons(keywords: list[str], text: str, vectors: Mapping[str, Sequence[float]]) -> list[str]:
    reasons = []
    for keyword in dict.fromkeys(keywords):
        if not keyword.strip() or exact_keyword(keyword, text) or keyword not in vectors or text not in vectors:
            continue
        similarity = cosine(vectors[keyword], vectors[text])
        if similarity is not None and similarity >= SEMANTIC_THRESHOLD:
            reasons.append(f"Khớp phong cách {keyword}")
    return reasons


def check_color(offer: Offer, color: Color | None) -> CheckResult:
    if color is not None and offer.color is None:
        return CheckResult(name="color", status="unverified", reason="color_unknown",
                           message="Chưa xác minh màu của biến thể.")
    passed = color is None or offer.color == color
    return CheckResult(name="color", status="pass" if passed else "fail",
                       reason="ok" if passed else "color_mismatch", message=f"Màu {offer.color_label}.")


def check_category(offer: Offer, category: Category | None) -> CheckResult:
    passed = category is None or offer.category == category
    return CheckResult(name="category", status="pass" if passed else "fail",
                       reason="ok" if passed else "category_mismatch", message="Kiểm tra danh mục.")
