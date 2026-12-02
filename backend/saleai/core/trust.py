"""Dấu hiệu đáng ngờ của shop và giá (v1.2). Chỉ cảnh báo `unverified`; không `fail`, không đổi tổng tiền."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from fractions import Fraction
from statistics import median
from urllib.parse import urlsplit

from saleai.core.total import format_vnd
from saleai.schemas.shop import CheckResult, Offer

MIN_GROUP = 3  # cần ít nhất ngần này offer cùng danh mục mới so giá được
PRICE_RATIO_NUM, PRICE_RATIO_DEN = 1, 2  # giá < 50% trung vị
MIN_REVIEWS = 10
MAX_JSON_SAFE_INTEGER = 2**53 - 1
MOCK_HOST = "example.com"
LIVE_HOSTS = {"polido": "polido.vn", "myo": "myo.vn", "elly": "elly.vn"}
# "khac" gom nhiều loại hàng không liên quan nên giá trung vị không có nghĩa để so.
NOT_COMPARABLE = {"khac"}
type MedianPrice = int | float | Fraction


def category_medians(offers: Iterable[Offer]) -> dict[str, MedianPrice]:
    """Trung vị `price_vnd` theo danh mục trong cùng lượt tìm; bỏ danh mục có < 3 offer."""
    groups: dict[str, list[int]] = defaultdict(list)
    for offer in offers:
        if offer.category not in NOT_COMPARABLE:
            groups[offer.category].append(offer.price_vnd)
    return {
        category: median([Fraction(price) for price in prices])
        for category, prices in groups.items() if len(prices) >= MIN_GROUP
    }


def price_anomaly(offer: Offer, category_median: MedianPrice | None) -> bool:
    return (category_median is not None and category_median > 0
            and offer.price_vnd * PRICE_RATIO_DEN < category_median * PRICE_RATIO_NUM)


def low_reviews(offer: Offer) -> bool:
    return offer.rating is not None and offer.review_count < MIN_REVIEWS


def allowed_hosts(offer: Offer) -> set[str]:
    if offer.source == "woocommerce":
        host = LIVE_HOSTS.get(offer.shop_id)
        return {host, f"www.{host}"} if host else set()
    return {MOCK_HOST}


def url_mismatch(offer: Offer) -> bool:
    try:
        parts = urlsplit(offer.url)
    except ValueError:
        return True
    return (
        parts.scheme != "https"
        or parts.netloc.casefold() not in allowed_hosts(offer)
        or "\\" in offer.url or any(char.isspace() or ord(char) < 32 for char in offer.url)
    )


def check(offer: Offer, category_median: MedianPrice | None = None) -> CheckResult | None:
    """Một check `trust` duy nhất khi có ít nhất một dấu hiệu, ngược lại None (offer bình thường không có check này)."""
    reasons: list[tuple[str, str]] = []
    numbers: dict[str, int | float | str | None] = {}
    if category_median is not None and price_anomaly(offer, category_median):
        whole = int(category_median)
        median_label = format_vnd(whole)
        median_value: int | float | str = whole if whole <= MAX_JSON_SAFE_INTEGER else str(whole)
        if category_median != whole:
            # Trung vị các giá nguyên có thể lẻ nửa đồng khi số mẫu chẵn.
            median_label = median_label.removesuffix("đ") + ",5đ"
            median_value = float(category_median) if whole < 2**52 else f"{whole}.5"
        reasons.append(("price_anomaly", f"Giá {format_vnd(offer.price_vnd)} thấp hơn một nửa mức thường thấy "
                                         f"({median_label}) của cùng loại"))
        price_value = offer.price_vnd if offer.price_vnd <= MAX_JSON_SAFE_INTEGER else str(offer.price_vnd)
        numbers.update(price_vnd=price_value, median_price_vnd=median_value)
    if low_reviews(offer):
        reasons.append(("low_reviews", f"Mới có {offer.review_count} đánh giá, chưa đủ để tin"))
        numbers["review_count"] = offer.review_count
    if url_mismatch(offer):
        reasons.append(("url_mismatch", "Liên kết không thuộc trang của shop"))
    if not reasons:
        return None
    message = "Cần cẩn thận: " + "; ".join(text for _, text in reasons) + "."
    return CheckResult(name="trust", status="unverified", reason=reasons[0][0], message=message, numbers=numbers)
