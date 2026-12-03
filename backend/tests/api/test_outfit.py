from dataclasses import replace

from fastapi.testclient import TestClient

from saleai.config import settings
from saleai.main import create_app

REQUEST = {
    "top_category": "ao_so_mi", "top_size": "L", "bottom_category": "quan_tay",
    "bottom_size": "M", "budget_max_vnd": 900_000,
}


def test_outfit_page_and_verified_budget(client):
    assert client.get("/demo-store/outfit").status_code == 200
    assert client.get("/demo-store/outfit.js").status_code == 200
    response = client.post("/demo-store/api/outfit", json=REQUEST)
    assert response.status_code == 200
    result = response.json()
    assert result["budget_status"] == "pass"
    assert [item["size"] for item in result["items"]] == ["L", "M"]
    assert result["total_vnd"] == sum(
        item["price_vnd"] + item["shipping_fee_vnd"] - item["verified_discount_vnd"] for item in result["items"]
    )
    assert result["total_vnd"] + result["remaining_vnd"] == REQUEST["budget_max_vnd"]

    for item in result["items"]:
        drift = {"offer_id": item["offer_id"], "stock_by_size": {item["size"]: 0}}
        assert client.post("/shop/demo/drift", json=drift).status_code == 200
    updated = client.post("/demo-store/api/outfit", json=REQUEST).json()
    assert {item["offer_id"] for item in result["items"]}.isdisjoint(item["offer_id"] for item in updated["items"])


def test_outfit_unverified_and_tight_budget(client):
    result = client.post("/demo-store/api/outfit", json={**REQUEST, "top_size": "UNKNOWN"}).json()
    assert result["budget_status"] == "unverified"
    assert result["total_vnd"] is None and result["items"] == []
    result = client.post("/demo-store/api/outfit", json={**REQUEST, "budget_max_vnd": 1}).json()
    assert result["budget_status"] == "fail"
    assert result["over_budget_vnd"] == result["total_vnd"] - 1
    assert client.post("/demo-store/api/outfit", json={**REQUEST, "budget_max_vnd": True}).status_code == 422


def test_outfit_is_hidden_outside_demo_mode(tmp_path):
    with TestClient(create_app(replace(settings, demo_mode=False, db_path=tmp_path / "profiles.sqlite3"))) as client:
        assert client.get("/demo-store/outfit").status_code == 404
        assert client.post("/demo-store/api/outfit", json=REQUEST).status_code == 404
