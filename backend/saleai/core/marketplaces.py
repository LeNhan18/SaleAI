"""Chuẩn hoá link và so tổng tiền người dùng nhập; không truy cập sàn."""

from __future__ import annotations

import re
from urllib.parse import quote, unquote, urlsplit

from saleai.schemas.marketplaces import (
    BudgetStatus,
    LinkKind,
    Marketplace,
    MarketplaceCandidate,
    MarketplaceDestination,
    MarketplacePrepareRequest,
    MarketplacePrepareResponse,
)

_CATEGORIES = {
    "ao_so_mi": "áo sơ mi", "ao_thun": "áo thun", "quan_tay": "quần tây",
    "quan_jean": "quần jean", "vay": "váy", "tui_xach": "túi xách", "khac": "",
}
_COLORS = {
    "trang": "trắng", "den": "đen", "xanh_nhat": "xanh nhạt", "xanh_navy": "xanh navy",
    "xam": "xám", "be": "be", "hong": "hồng", "khac": "",
}
_SHOPEE = {"shopee.vn", "www.shopee.vn"}
_SHOPEE_SHORT = {"s.shopee.vn", "vn.shp.ee"}
_TIKTOK_WEB = {"tiktok.com", "www.tiktok.com"}
_TIKTOK = _TIKTOK_WEB | {"shop.tiktok.com"}
_TIKTOK_SHORT = {"vt.tiktok.com", "vm.tiktok.com"}
_TOKEN = re.compile(r"/[A-Za-z0-9_-]{3,128}/?")
_SHOPEE_PRODUCT = re.compile(r"/(?:product/[1-9][0-9]*/[1-9][0-9]*|[^/]+-i\.[1-9][0-9]*\.[1-9][0-9]*)/?")
_TIKTOK_PRODUCT = re.compile(
    r"/(?:view/product/[1-9][0-9]*|shop/pdp/[^/]+/[1-9][0-9]*)/?",
)
_TIKTOK_VN_PRODUCT = re.compile(r"/vn/pdp/(?:[^/]+/)?[1-9][0-9]*/?")


def normalize_link(url: str) -> tuple[Marketplace, str, LinkKind]:
    """Chỉ cho phép host cố định và đường dẫn sản phẩm/chia sẻ đã biết."""
    if any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in url) or "\\" in url:
        raise ValueError("Link sản phẩm chưa hợp lệ.")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if (
            parts.scheme != "https" or not host or parts.username is not None or parts.password is not None
            or parts.netloc.casefold() != host or "%" in parts.netloc
        ):
            raise ValueError("Link sản phẩm chưa hợp lệ.")
        path = unquote(parts.path, errors="strict")
        if (
            path.count("/") != parts.path.count("/") or any(char in path for char in "\\%?#")
            or any(char.isspace() or ord(char) < 33 or ord(char) == 127 for char in path)
            or any(segment in {".", ".."} for segment in path.split("/"))
        ):
            raise ValueError("Link sản phẩm chưa hợp lệ.")
    except (ValueError, UnicodeError):
        raise ValueError("Link sản phẩm chưa hợp lệ.") from None
    if host in _SHOPEE and _SHOPEE_PRODUCT.fullmatch(path):
        ids = re.search(r"(?:/product/|-i\.)([1-9][0-9]*)[/.]([1-9][0-9]*)/?$", path)
        if ids is None:
            raise ValueError("Link sản phẩm chưa hợp lệ.")
        return "shopee", f"https://shopee.vn/product/{ids[1]}/{ids[2]}", "product_page"
    elif host in _SHOPEE_SHORT and _TOKEN.fullmatch(path):
        marketplace, kind = "shopee", "shared_link"
    elif host in _TIKTOK and _TIKTOK_PRODUCT.fullmatch(path):
        marketplace, kind = "tiktok_shop", "product_page"
    elif host == "shop.tiktok.com" and _TIKTOK_VN_PRODUCT.fullmatch(path):
        marketplace, kind = "tiktok_shop", "product_page"
    elif host in _TIKTOK_WEB and path.startswith("/shop/") and _TIKTOK_VN_PRODUCT.fullmatch(path[5:]):
        host, path = "shop.tiktok.com", path[5:]
        marketplace, kind = "tiktok_shop", "product_page"
    elif host in _TIKTOK_SHORT and _TOKEN.fullmatch(path):
        marketplace, kind = "tiktok_shop", "shared_link"
    else:
        raise ValueError("Chỉ nhận link sản phẩm hoặc link chia sẻ Shopee Việt Nam và TikTok Shop.")
    return marketplace, f"https://{host}{quote(path, safe='/-._~')}", kind


def budget_status(price: int | None, shipping: int | None, budget: int | None) -> tuple[int | None, BudgetStatus]:
    total = price + shipping if price is not None and shipping is not None else None
    if total is None or budget is None:
        return total, "unverified"
    return total, "pass" if total <= budget else "fail"


def prepare(body: MarketplacePrepareRequest) -> MarketplacePrepareResponse:
    search_term = " ".join(filter(None, [_CATEGORIES.get(body.category, ""), _COLORS.get(body.color, "")]))
    shopee_url = "https://shopee.vn/search?keyword=" + quote(search_term, safe="") if search_term else "https://shopee.vn/"
    candidates = []
    for row in body.candidates:
        marketplace, url, kind = normalize_link(row.url)
        total, status = budget_status(row.price_vnd, row.shipping_fee_vnd, body.budget_max_vnd)
        candidates.append(MarketplaceCandidate(
            marketplace=marketplace, open_url=url, link_kind=kind, price_vnd=row.price_vnd,
            shipping_fee_vnd=row.shipping_fee_vnd, total_vnd=total, budget_status=status,
        ))
    eligible = [
        index for index, row in enumerate(candidates)
        if row.total_vnd is not None and (body.budget_max_vnd is None or row.total_vnd <= body.budget_max_vnd)
    ]
    recommended = min(eligible, key=lambda index: candidates[index].total_vnd) if eligible else None
    return MarketplacePrepareResponse(
        search_term=search_term,
        destinations=[MarketplaceDestination(marketplace="shopee", url=shopee_url),
                      MarketplaceDestination(marketplace="tiktok_shop", url="https://shop.tiktok.com/vn")],
        candidates=candidates, recommended_index=recommended,
    )
