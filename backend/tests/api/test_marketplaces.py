from urllib.parse import parse_qs, urlsplit

import pytest

PREPARE_PATH = "/shop/marketplaces/prepare"


def test_prepare_search_uses_category_and_color(client):
    response = client.post(PREPARE_PATH, json={"category": "ao_so_mi", "color": "xanh_nhat"})
    assert response.status_code == 200
    result = response.json()
    assert result["search_term"] == "áo sơ mi xanh nhạt"
    shopee, tiktok = result["destinations"]
    shopee_url = urlsplit(shopee["url"])
    assert shopee["marketplace"] == "shopee"
    assert shopee_url.hostname == "shopee.vn"
    assert shopee_url.path == "/search"
    assert parse_qs(shopee_url.query) == {"keyword": ["áo sơ mi xanh nhạt"]}
    assert tiktok == {"marketplace": "tiktok_shop", "url": "https://shop.tiktok.com/vn"}
    assert result["candidates"] == []
    assert result["recommended_index"] is None


def test_prepare_without_intent_opens_marketplace_landing_page(client):
    response = client.post(PREPARE_PATH, json={})
    assert response.status_code == 200
    assert response.json()["search_term"] == ""
    shopee_url = urlsplit(response.json()["destinations"][0]["url"])
    assert shopee_url.hostname == "shopee.vn"
    assert shopee_url.path in ("", "/")
    assert not shopee_url.query


def test_prepare_compares_two_marketplaces_and_returns_clean_product_links(client):
    response = client.post(PREPARE_PATH, json={
        "budget_max_vnd": 500_000,
        "candidates": [
            {
                "url": "https://shopee.vn/ao-so-mi-i.123.456?utm_source=test#reviews",
                "price_vnd": 470_000,
                "shipping_fee_vnd": 30_000,
            },
            {
                "url": "https://shop.tiktok.com/vn/pdp/1730012345678900000?source=share",
                "price_vnd": 450_000,
                "shipping_fee_vnd": 0,
            },
        ],
    })
    assert response.status_code == 200
    result = response.json()
    shopee, tiktok = result["candidates"]
    assert shopee["marketplace"] == "shopee"
    assert not urlsplit(shopee["open_url"]).query
    assert not urlsplit(shopee["open_url"]).fragment
    assert shopee["link_kind"] == "product_page"
    assert shopee["total_vnd"] == 500_000
    assert shopee["budget_status"] == "pass"
    assert tiktok == {
        "marketplace": "tiktok_shop",
        "open_url": "https://shop.tiktok.com/vn/pdp/1730012345678900000",
        "link_kind": "product_page",
        "price_vnd": 450_000,
        "shipping_fee_vnd": 0,
        "total_vnd": 450_000,
        "budget_status": "pass",
    }
    assert result["recommended_index"] == 1


@pytest.mark.parametrize("payload", [
    {"candidates": [{"url": "https://shopee.vn.evil.example/product/123/456"}]},
    {"candidates": [{"url": "https://shopee.vn/checkout"}]},
    {"candidates": [{"url": "https://shopee.vn/product/123/456", "price_vnd": True}]},
    {"candidates": [{"url": "https://shopee.vn/product/123/456", "shipping_fee_vnd": -1}]},
    {"candidates": [{"url": "https://shopee.vn/product/123/456", "price_vnd": "500000"}]},
    {"candidates": [{"url": "https://shopee.vn/product/123/456"}] * 6},
    {"candidates": [{"url": "https://shopee.vn/product/123/456", "cookie": "private"}]},
    {"budget_max_vnd": -1},
])
def test_prepare_rejects_invalid_request(client, payload):
    response = client.post(PREPARE_PATH, json=payload)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
