import pytest

from saleai.core.marketplaces import budget_status, normalize_link, prepare
from saleai.schemas.marketplaces import MarketplaceCandidateInput, MarketplacePrepareRequest


@pytest.mark.parametrize(("price", "ship", "budget", "total", "status"), [
    (470_000, 30_000, 500_000, 500_000, "pass"),
    (470_000, 30_001, 500_000, 500_001, "fail"),
    (500_000, None, 500_000, None, "unverified"),
    (500_001, None, 500_000, None, "unverified"),
    (None, 30_000, 500_000, None, "unverified"),
    (0, 0, 0, 0, "pass"),
    (470_000, 30_000, None, 500_000, "unverified"),
])
def test_budget_uses_entered_amounts(price, ship, budget, total, status):
    assert budget_status(price, ship, budget) == (total, status)


@pytest.mark.parametrize(("budget", "recommended"), [(500_000, 1), (None, 1), (399_999, None)])
def test_recommendation_uses_complete_total_with_stable_tie_order(budget, recommended):
    result = prepare(MarketplacePrepareRequest(
        budget_max_vnd=budget,
        candidates=[
            MarketplaceCandidateInput(
                url="https://shopee.vn/product/100/200", price_vnd=100_000,
            ),
            MarketplaceCandidateInput(
                url="https://shopee.vn/product/100/201", price_vnd=380_000, shipping_fee_vnd=20_000,
            ),
            MarketplaceCandidateInput(
                url="https://shop.tiktok.com/vn/pdp/123456789", price_vnd=400_000, shipping_fee_vnd=0,
            ),
        ],
    ))
    assert [row.total_vnd for row in result.candidates] == [None, 400_000, 400_000]
    assert result.recommended_index == recommended


@pytest.mark.parametrize(("url", "expected"), [
    (
        "https://shopee.vn/%C3%81o-s%C6%A1-mi-i.123.456?extra=1",
        ("shopee", "https://shopee.vn/product/123/456", "product_page"),
    ),
    (
        "https://s.shopee.vn/abc123?redirect=https://example.invalid",
        ("shopee", "https://s.shopee.vn/abc123", "shared_link"),
    ),
    (
        "https://vt.tiktok.com/ZSabc123/#share",
        ("tiktok_shop", "https://vt.tiktok.com/ZSabc123/", "shared_link"),
    ),
    (
        "https://shop.tiktok.com/vn/pdp/123456789?source=share",
        ("tiktok_shop", "https://shop.tiktok.com/vn/pdp/123456789", "product_page"),
    ),
    (
        "https://www.tiktok.com/shop/vn/pdp/ao-so-mi/123456789",
        ("tiktok_shop", "https://shop.tiktok.com/vn/pdp/ao-so-mi/123456789", "product_page"),
    ),
])
def test_normalize_supported_links(url, expected):
    assert normalize_link(url) == expected


@pytest.mark.parametrize("url", [
    "http://shopee.vn/product/123/456",
    "https://shop.tiktok.com.example.invalid/vn/pdp/123",
    "https://example.invalid@shopee.vn/product/123/456",
    "https://shopee.vn:443/product/123/456",
    "https://shopee.vn%2f.example.invalid/product/123/456",
    "https://shopee.vn\\@example.invalid/product/123/456",
    "https://shopee.vn\t/product/123/456",
    "https://shopee.vn/search?keyword=ao",
    "https://vt.tiktok.com/redirect/anything",
    "https://www.tiktok.com/@someone/video/123",
])
def test_normalize_rejects_nonproduct_and_ambiguous_links(url):
    with pytest.raises(ValueError):
        normalize_link(url)
