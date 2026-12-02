import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_catalog_is_fictional_and_complete():
    shops = json.loads((ROOT / "data/catalog/shops.json").read_text(encoding="utf-8"))
    products = json.loads((ROOT / "data/catalog/products.json").read_text(encoding="utf-8"))
    assert len(shops) == 6
    assert len(products) == 32
    assert all("(HƯ CẤU)" in s["shop_name"] for s in shops)
    assert all(s["url"].startswith("https://example.com/saleai-demo/") for s in shops)
    assert all(1 <= len(p["variants"]) <= 3 for p in products)
    assert any(p["size_chart"] is None for p in products)
    assert any(p["shipping_fee_vnd"] is None for p in products)
    for name in ["search_white", "search_lightblue"]:
        fixture = json.loads((ROOT / f"frontend/mocks/{name}.json").read_text(encoding="utf-8"))
        for item in fixture["results"] + fixture["rejected"]:
            offer = item["offer"]
            product = next(p for p in products if p["product_id"] == offer["product_id"])
            for key in ["price_vnd", "shipping_fee_vnd", "size_chart", "rating", "review_count", "return_days"]:
                assert product[key] == offer[key]
            variant = next(v for v in product["variants"] if v["color"] == offer["color"])
            assert variant["stock_by_size"] == offer["stock_by_size"]
