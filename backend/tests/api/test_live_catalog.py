from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from saleai.adapters.woocommerce import CatalogUnavailable, WooCommerceCatalog
from saleai.config import settings
from saleai.main import create_app
from saleai.schemas.shop import ShoppingIntent


def product(shop, id_, name, *, kind="simple", price="300000", **fields):
    url = f"https://{shop.host}/san-pham/mau-test/"
    return {
        "id": id_, "type": kind, "name": name, "permalink": url, "has_options": kind == "variable",
        "prices": {"price": price, "currency_code": "VND", "currency_minor_unit": 0},
        "images": [{"src": url + "anh.jpg"}],
        "is_in_stock": True, "is_purchasable": True, "is_on_backorder": False,
        **fields,
    }


@pytest.fixture
def storefront():
    state = {"price": "450000", "available": True, "blocked": set(), "calls": []}

    def fetch(shop, suffix):
        state["calls"].append((shop.key, suffix))
        if shop.key in state["blocked"]:
            raise CatalogUnavailable
        if shop.key == "polido":
            parent = product(shop, 10, "Sơ mi", kind="variable", price="90000", variations=[
                {"id": 11, "attributes": [{"name": "Kích cỡ", "value": "l"}, {"name": "Màu sắc", "value": "trang"}]},
                {"id": 12, "attributes": [{"name": "Kích cỡ", "value": "m"}, {"name": "Màu sắc", "value": "trang"}]},
            ])
            variant = product(shop, 11, "", kind="variation", parent=10, price=state["price"],
                              is_in_stock=state["available"],
                              permalink=f"https://{shop.host}/mau/?attribute_size=l&add-to-cart=11")
            recalled = product(shop, 12, "", kind="variation", parent=999)
            if suffix == "/10":
                return parent
            if suffix == "/11":
                return variant
            if parse_qs(urlsplit(suffix).query).get("type") == ["variation"]:
                return [variant, recalled]
            return [parent]
        if shop.key == "myo":
            simple = product(shop, 10, "Áo thun", has_options=True)
            return simple if suffix == "/10" else [simple]
        bag = product(shop, 10, "Túi xách", kind="variable", variations=[
            {"id": 11, "attributes": [{"name": "Màu sắc", "value": "Đen"}]},
        ])
        v = product(shop, 11, "", kind="variation", parent=10, is_on_backorder=True)
        if suffix == "/10":
            return bag
        if suffix == "/11":
            return v
        return [v] if parse_qs(urlsplit(suffix).query).get("type") == ["variation"] else [bag]

    return state, fetch


@pytest.fixture
def live_client(tmp_path, storefront):
    state, fetch = storefront
    config = replace(
        settings, db_path=tmp_path / "profile.sqlite3", ai_mode="mock", catalog_mode="live", demo_mode=True,
    )
    with TestClient(create_app(config)) as client:
        client.app.state.shop.catalog = WooCommerceCatalog(fetch)
        yield client, state


def test_three_sources_search_photos_exact_variants_and_honest_unknowns(live_client):
    client, _ = live_client
    response = client.post("/shop/search", json={"intent": {}})
    assert response.is_success
    results = {item["offer"]["shop_id"]: item for item in response.json()["results"]}
    assert set(results) == {"polido", "myo", "elly"}
    assert all(item["offer"]["image_url"] and item["offer"]["url"].startswith("https://") for item in results.values())
    assert all(item["total_vnd"] is None and not item["all_pass"] for item in results.values())
    assert len({item["offer"]["product_id"] for item in results.values()}) == 3
    polido = results["polido"]["offer"]
    assert polido["offer_id"] == "polido-10-11" and polido["price_vnd"] == 450000
    assert polido["variant_size"] == "L" and polido["stock_by_size"] is None
    assert results["polido"]["recommended_size"] is None
    statuses = {name: {c["name"]: c["status"] for c in row["checks"]} for name, row in results.items()}
    assert statuses["polido"]["stock"] == "pass" and statuses["polido"]["size"] == "unverified"
    assert statuses["myo"]["stock"] == statuses["elly"]["stock"] == "unverified"


@pytest.mark.parametrize("invalid_parent", [10.0, "10", None])
def test_search_and_recheck_reject_variant_with_invalid_parent_id(storefront, invalid_parent):
    _, original_fetch = storefront

    def fetch(shop, suffix):
        result = original_fetch(shop, suffix)
        rows = result if isinstance(result, list) else [result]
        for row in rows:
            if isinstance(row, dict) and row.get("type") == "variation":
                row["parent"] = invalid_parent
        return result

    catalog = WooCommerceCatalog(fetch)
    offers, unavailable = catalog.search(ShoppingIntent(category="ao_so_mi"))
    assert offers == [] and unavailable == []
    assert catalog.get_offer("polido-10-11") is None


@pytest.mark.parametrize("options", [None, 1, "false", "missing"])
def test_parent_stock_needs_explicit_confirmation_that_no_options_are_required(options):
    from saleai.adapters.woocommerce import SHOPS, _offer
    from saleai.core import stock

    shop = SHOPS[1]
    simple = product(shop, 10, "Áo thun", has_options=options)
    if options == "missing":
        simple.pop("has_options")
    offer = _offer(shop, simple, simple, None)
    assert offer.in_stock is None
    assert stock.check(offer, None).status == "unverified"


def test_recheck_reads_fresh_price_then_withdraws_sold_out_variant(live_client):
    client, state = live_client
    intent = {"category": "ao_so_mi", "color": "trang", "budget_max_vnd": 500000}
    data = {"intent": intent, "anon_id": "8f6c1b52-3c1e-4e0a-9d3e-cccccccccccc"}
    assert client.post("/shop/search", json=data).is_success
    url = "/shop/offers/polido-10-11/recheck"
    state["price"] = "470000"
    changed = client.post(url, json={**data, "size": "L"}).json()
    assert changed["status"] == "changed"
    assert changed["changes"] == [{"field": "price_vnd", "before": 450000, "after": 470000}]
    assert changed["open_url"] == "https://polido.vn/mau/?attribute_size=l"
    state["available"] = False
    gone = client.post(url, json={**data, "size": "L"}).json()
    assert gone["status"] == "no_longer_fits"
    assert any(check["reason"] == "out_of_stock" for check in gone["result"]["checks"])
    assert client.post("/shop/demo/drift", json={"reset": True}).status_code == 404
    assert client.post("/shop/offers/polido-10-12/recheck", json=data).status_code == 404


def test_partial_failure_and_all_sources_unavailable(live_client):
    client, state = live_client
    state["blocked"] = {"polido"}
    response = client.post("/shop/search", json={"intent": {}}).json()
    assert response["unavailable_shops"] == ["POLIDO"]
    assert {r["offer"]["shop_id"] for r in response["results"]} == {"myo", "elly"}
    assert client.post("/shop/search", json={"intent": {"category": "ao_so_mi"}}).status_code == 503


@pytest.mark.parametrize(("text", "category", "budget"), [
    ("Tìm áo sơ mi trắng dưới 500.000đ", "ao_so_mi", 500000),
    ("Tìm áo thun dưới 350k", "ao_thun", 350000),
    ("Tìm túi xách màu đen tối đa 2.000.000đ", "tui_xach", 2000000),
])
def test_live_catalog_demo_intents_without_llm(live_client, text, category, budget):
    client, _ = live_client
    response = client.post("/shop/intent", json={"text": text}).json()
    assert response["intent"]["category"] == category
    assert response["intent"]["budget_max_vnd"] == budget


@pytest.mark.parametrize("text", [
    "Tìm túi xách dưới 1,5 triệu",
    "Tìm áo thun không màu đen dưới 350k",
    "Tìm áo sơ mi trắng dưới 500k, nhận trước thứ Hai",
    "Tìm áo sơ mi không polyester",
])
def test_simple_intent_does_not_drop_unsupported_constraints(live_client, text):
    client, _ = live_client
    response = client.post("/shop/intent", json={"text": text}).json()
    assert response["needs_clarification"] == ["category"]
    assert response["intent"]["color"] is None


def test_adapter_rejects_unsupported_currency_and_offsite_links():
    def fetch(shop, suffix):
        return [
            product(shop, 1, "Áo thun", permalink="https://myo.vn@another.example/path"),
            product(shop, 2, "Áo thun", prices={"price": "3", "currency_code": "USD", "currency_minor_unit": 0}),
            product(shop, 3, "Áo thun", prices={"price": "3000", "currency_code": "VND", "currency_minor_unit": 2}),
            product(shop, 4, "Áo thun", images=[]),
        ]

    offers, unavailable = WooCommerceCatalog(fetch).search(ShoppingIntent(category="ao_thun"))
    assert len(offers) == 2 and not unavailable
    assert all(row.price_vnd == 30 and row.offer_id.endswith("-3") for row in offers)


def test_search_cache_60s_per_shop_and_query_recheck_always_fresh():
    from saleai.adapters import woocommerce

    now = [1000.0]
    calls = []

    def fetch(shop, suffix):
        calls.append((shop.key, suffix))
        item = product(shop, 10, "Áo thun")
        return item if suffix == "/10" else [item]

    catalog = WooCommerceCatalog(fetch, clock=lambda: now[0])
    intent = ShoppingIntent(category="ao_thun")
    first, _ = catalog.search(intent)
    count = len(calls)
    assert count == 2  # polido + myo
    second, _ = catalog.search(intent)
    assert len(calls) == count and [o.offer_id for o in second] == [o.offer_id for o in first]
    second[0].price_vnd = 1  # sửa bản trả về không làm bẩn cache
    assert catalog.search(intent)[0][0].price_vnd == first[0].price_vnd
    catalog.search(ShoppingIntent(category="ao_thun", color="den"))  # truy vấn khác → gọi mới
    assert len(calls) == count + 2
    before = len(calls)
    assert catalog.get_offer("myo-10") is not None
    assert catalog.get_offer("myo-10") is not None
    assert len(calls) == before + 2  # recheck không cache
    now[0] += woocommerce.SEARCH_TTL + 1
    catalog.search(intent)
    assert len(calls) == before + 4


def test_recheck_invalidates_all_queries_of_changed_shop_only():
    calls = []
    prices = {"polido": "300000", "myo": "280000"}

    def fetch(shop, suffix):
        calls.append((shop.key, suffix))
        offer = product(shop, 10, "Áo thun đen", price=prices[shop.key])
        return offer if suffix == "/10" else [offer]

    catalog = WooCommerceCatalog(fetch)
    intents = [ShoppingIntent(category="ao_thun"), ShoppingIntent(category="ao_thun", color="den")]
    for intent in intents:
        catalog.search(intent)
    assert len(calls) == 4
    prices["polido"] = "420000"
    assert catalog.get_offer("polido-10").price_vnd == 420000

    for intent in intents:
        offers, unavailable = catalog.search(intent)
        assert {item.shop_id: item.price_vnd for item in offers} == {"polido": 420000, "myo": 280000}
        assert not unavailable
    assert [shop for shop, _ in calls[4:]] == ["polido", "polido", "polido"]


def test_missing_rechecked_offer_is_not_returned_from_warm_cache():
    removed = False

    def fetch(shop, suffix):
        if removed and shop.key == "polido":
            return None if suffix == "/10" else []
        offer = product(shop, 10, "Áo thun")
        return offer if suffix == "/10" else [offer]

    catalog = WooCommerceCatalog(fetch)
    intent = ShoppingIntent(category="ao_thun")
    assert {item.shop_id for item in catalog.search(intent)[0]} == {"polido", "myo"}
    removed = True
    assert catalog.get_offer("polido-10") is None
    assert {item.shop_id for item in catalog.search(intent)[0]} == {"myo"}


@pytest.mark.parametrize("warm,overlap_price,fresh_price", [
    (True, "300000", "420000"), (True, "470000", "300000"), (False, "300000", None),
])
def test_concurrent_search_cannot_restore_cache_invalidated_by_recheck(warm, overlap_price, fresh_price):
    now = [1000.0]
    price = ["300000"]
    old_ready = Event()
    finish_old = Event()
    block_next = [False]

    def fetch(shop, suffix):
        row = product(shop, 10, "Áo sơ mi", price=price[0]) if price[0] is not None else None
        if suffix == "/10":
            return row
        if block_next[0]:
            block_next[0] = False
            old_ready.set()
            assert finish_old.wait(3)
        return [row] if row else []

    catalog = WooCommerceCatalog(fetch, clock=lambda: now[0])
    intent = ShoppingIntent(category="ao_so_mi")
    if warm:
        assert catalog.search(intent)[0][0].price_vnd == 300000
        now[0] += 61
    price[0] = overlap_price
    expected = [int(fresh_price)] if fresh_price else []
    block_next[0] = True
    with ThreadPoolExecutor(max_workers=1) as requests:
        old = requests.submit(catalog.search, intent)
        try:
            assert old_ready.wait(3)
            price[0] = fresh_price
            read = catalog.get_offer("polido-10")
            assert ([read.price_vnd] if read else []) == expected
        finally:
            finish_old.set()
        assert [offer.price_vnd for offer in old.result(timeout=3)[0]] == expected
    assert [offer.price_vnd for offer in catalog.search(intent)[0]] == expected


def test_newly_matching_offer_invalidates_empty_query_result():
    color = ["den"]

    def fetch(shop, suffix):
        choice = {"id": 11, "attributes": [{"name": "Màu sắc", "value": color[0]}]}
        parent = product(shop, 10, "Áo sơ mi", kind="variable", variations=[choice])
        variant = product(shop, 11, "", kind="variation", parent=10)
        if suffix == "/10":
            return parent
        if suffix == "/11":
            return variant
        if parse_qs(urlsplit(suffix).query).get("type") == ["variation"]:
            return [variant]
        return [parent]

    catalog = WooCommerceCatalog(fetch)
    intent = ShoppingIntent(category="ao_so_mi", color="trang")
    assert catalog.search(intent)[0] == []
    color[0] = "trang"
    assert catalog.get_offer("polido-10-11").color == "trang"
    assert [offer.offer_id for offer in catalog.search(intent)[0]] == ["polido-10-11"]


def test_failed_shop_is_not_cached_and_user_agent_is_generic():
    from saleai.adapters import woocommerce

    state = {"down": True}

    def fetch(shop, suffix):
        if state["down"]:
            raise CatalogUnavailable
        return [product(shop, 10, "Áo thun")]

    catalog = WooCommerceCatalog(fetch)
    assert catalog.search(ShoppingIntent(category="ao_thun"))[0] == []
    state["down"] = False
    assert catalog.search(ShoppingIntent(category="ao_thun"))[0]
    assert woocommerce.USER_AGENT == "SaleAI/0.1 (+https://github.com/LeNhan18/SaleAI)"


def test_variant_image_prefers_own_then_color_match_then_parent():
    from saleai.adapters.woocommerce import SHOPS, _image

    shop = SHOPS[0]
    base = f"https://{shop.host}/wp-content/"
    white = {"id": 1, "src": base + "ao-trang.jpg", "name": "ao-trang", "alt": ""}
    black = {"id": 2, "src": base + "ao-den.jpg", "name": "ao-den", "alt": "Áo màu Đen"}
    parent = {"images": [white, black]}
    # Biến thể có ảnh riêng: dùng ảnh đó.
    own = {"id": 3, "src": base + "rieng.jpg", "name": "rieng", "alt": ""}
    assert _image(shop, {"images": [own]}, parent, "Đen") == own["src"]
    # Store API trả ảnh cha cho biến thể: chọn ảnh nhắc đúng màu thay vì ảnh đầu tiên (trắng).
    assert _image(shop, {"images": [white, black]}, parent, "Đen") == black["src"]
    assert _image(shop, {"images": []}, parent, "Trắng") == white["src"]
    # Không biết màu hoặc không ảnh nào nhắc màu: ảnh riêng, rồi ảnh cha; không có ảnh hợp lệ → None.
    assert _image(shop, {"images": [own]}, parent, None) == own["src"]
    assert _image(shop, {"images": []}, parent, "Xanh") == white["src"]
    offsite = {"id": 9, "src": "https://another.example/x.jpg"}
    assert _image(shop, {"images": [offsite]}, {"images": []}, "Đen") is None
    # Từ ghép không khớp nhầm: "den" không nằm trong "dental".
    other = {"id": 5, "src": base + "dental.jpg", "name": "dental", "alt": ""}
    assert _image(shop, {"images": []}, {"images": [other, black]}, "Đen") == black["src"]


@pytest.mark.parametrize("metadata", [
    {"alt": ""}, {"name": "renamed"}, {"id": 999}, {"alt": "", "name": "renamed", "id": 999},
])
def test_inherited_photo_metadata_changes_do_not_override_matching_color(metadata):
    from saleai.adapters.woocommerce import SHOPS, _image

    shop = SHOPS[0]
    white = {"id": 1, "src": f"https://{shop.host}/image-a.jpg", "name": "Ảnh Trắng", "alt": "Trắng"}
    black = {"id": 2, "src": f"https://{shop.host}/image-b.jpg", "name": "Ảnh Đen", "alt": "Đen"}
    inherited = {**white, **metadata}
    assert _image(shop, {"images": [inherited]}, {"images": [white, black]}, "Đen") == black["src"]


def test_parent_color_metadata_remains_available_for_inherited_sources():
    from saleai.adapters.woocommerce import SHOPS, _image

    shop = SHOPS[0]
    first = {"src": f"https://{shop.host}/image-a.jpg", "alt": "Trắng"}
    matching = {"src": f"https://{shop.host}/image-b.jpg", "alt": "Đen"}
    own = [{"src": first["src"], "alt": ""}, {"src": matching["src"], "alt": ""}]
    assert _image(shop, {"images": own}, {"images": [first, matching]}, "Đen") == matching["src"]


def test_image_source_identity_keeps_crop_query_and_ignores_fragment_or_metadata():
    from saleai.adapters.woocommerce import SHOPS, _image, _image_identity

    shop = SHOPS[0]
    src = f"https://{shop.host}/image-a.jpg"
    assert _image_identity(src + "?crop=one") != _image_identity(src + "?crop=two")
    assert _image_identity(src + "?crop=one#first") == _image_identity(src + "?crop=one#second")
    assert _image_identity(" " + src + "?crop=one&amp;size=small ") == _image_identity(
        src + "?crop=one&size=small",
    )
    parent = {"images": [
        {"src": src + "#first", "alt": "Trắng"},
        {"src": f"https://{shop.host}/image-b.jpg", "alt": "Đen"},
    ]}
    assert _image(shop, {"images": [{"src": src + "#second"}]}, parent, "Đen") == parent["images"][1]["src"]
