"""Đọc danh mục công khai của các shop được cấu hình sẵn qua WooCommerce Store API."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from html import unescape
from threading import Lock
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from saleai.adapters.mock_catalog import VN
from saleai.schemas.shop import Category, Color, Offer, ShoppingIntent

PAGE_SIZE = 12
VARIANT_LIMIT = 32
MAX_RESPONSE = 2_000_000
API_PATH = "/wp-json/wc/store/v1/products"
USER_AGENT = "SaleAI/0.1 (+https://github.com/LeNhan18/SaleAI)"
SEARCH_TTL = 60.0
CACHE_LIMIT = 128


@dataclass(frozen=True)
class Shop:
    key: str
    name: str
    host: str
    categories: frozenset[Category]


SHOPS = (
    Shop("polido", "POLIDO", "polido.vn", frozenset({"ao_so_mi", "ao_thun", "quan_tay", "quan_jean", "khac"})),
    Shop("myo", "MYO", "myo.vn", frozenset({"ao_thun", "quan_jean", "khac"})),
    Shop("elly", "ELLY", "elly.vn", frozenset({"tui_xach", "khac"})),
)


class CatalogUnavailable(RuntimeError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_json(shop: Shop, suffix: str) -> object:
    request = Request(
        f"https://{shop.host}{API_PATH}{suffix}",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=2.5 if suffix.startswith("/") else 5.0) as response:
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as exc:
        with exc:
            if exc.code == 404 and re.fullmatch(r"/[0-9]+", suffix):
                return None
        raise CatalogUnavailable from None
    except OSError:
        raise CatalogUnavailable from None
    if len(raw) <= MAX_RESPONSE:
        try:
            return json.loads(raw)
        except (ValueError, RecursionError):
            pass
    raise CatalogUnavailable


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return " ".join(re.findall("[a-z0-9]+", "".join(c for c in decomposed if not unicodedata.combining(c))))


def classify(text: str) -> Category:
    names: tuple[tuple[Category, str], ...] = (
        ("tui_xach", r"tui xach|tui deo"),
        ("ao_so_mi", r"so mi|sm|ao phong van"),
        ("ao_thun", r"ao thun|ao phong|polo"),
        ("quan_tay", r"quan tay|quan au"),
        ("quan_jean", r"quan jeans?|jeans?"),
        ("vay", r"vay|dam"),
    )
    for category, pattern in names:
        if re.search(rf"\b(?:{pattern})\b", text):
            return category
    return "khac"


COLORS: dict[str, Color] = {
    "trang": "trang", "den": "den", "xanh nhat": "xanh_nhat", "xanh da troi": "xanh_nhat",
    "xanh navy": "xanh_navy", "xanh than": "xanh_navy", "xam": "xam", "xam dam": "xam",
    "xam nhat": "xam", "be": "be", "hong": "hong",
}


def _text(value: object) -> str:
    return unescape(value).strip() if isinstance(value, str) else ""


def _id(value: object) -> int | None:
    return value if type(value) is int and 0 < value <= 999_999_999_999 else None


def _objects(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _url(value: object, shop: Shop, *, product: bool = False) -> str | None:
    raw = _text(value)
    if not raw or "\\" in raw or any(c.isspace() for c in raw):
        return None
    try:
        parts = urlsplit(raw)
        if (parts.scheme == "https" and parts.netloc in {shop.host, f"www.{shop.host}"}
                and parts.path.startswith("/") and not parts.path.startswith("//")):
            attributes = [(key, val) for key, val in parse_qsl(parts.query, max_num_fields=32)
                          if re.fullmatch(r"attribute_[a-zA-Z0-9_-]+", key)] if product else []
            return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(attributes), ""))
    except ValueError:
        pass
    return None


def _price(data: dict) -> int | None:
    prices = data.get("prices")
    if not isinstance(prices, dict) or prices.get("currency_code") != "VND":
        return None
    amount, minor = prices.get("price"), prices.get("currency_minor_unit")
    if not isinstance(amount, str) or not re.fullmatch(r"[0-9]{1,14}", amount) or type(minor) is not int:
        return None
    if not 0 <= minor <= 4:
        return None
    whole, remainder = divmod(int(amount), 10**minor)
    return whole if not remainder else None


def _attribute(choice: dict, names: set[str]) -> str:
    for attribute in _objects(choice.get("attributes")):
        if normalize(_text(attribute.get("name"))) in names:
            return _text(attribute.get("value"))
    return ""


def _options(parent: dict, choice: dict) -> tuple[Color | None, str, str | None]:
    color_names = {"mau", "mau sac", "color", "colour"}
    raw = _attribute(choice, color_names)
    label = raw
    for attr in _objects(parent.get("attributes")):
        if raw and normalize(_text(attr.get("name"))) in color_names:
            for term in _objects(attr.get("terms")):
                if normalize(_text(term.get("slug"))) == normalize(raw):
                    label = _text(term.get("name")) or raw
                    break
    size = _attribute(choice, {"kich co", "size", "co", "co ao"}).upper()
    return (COLORS.get(normalize(label), "khac") if label else None, label or "Chưa rõ",
            size if re.fullmatch(r"[A-Z0-9][A-Z0-9./ -]{0,7}", size) else None)


def _availability(item: dict) -> bool | None:
    if item.get("is_in_stock") is False or item.get("is_purchasable") is False:
        return False
    if item.get("is_in_stock") is True and item.get("is_purchasable") is True and item.get("is_on_backorder") is False:
        return True
    return None


def _image_identity(value: object) -> str:
    """Danh tính URL src đã kiểm tra: query phân biệt ảnh/crop, fragment không gửi tới server."""
    parts = urlsplit(_text(value))
    return urlunsplit((parts.scheme, parts.netloc.casefold(), parts.path, parts.query, ""))


def _image(shop: Shop, item: dict, parent: dict, color_label: str | None) -> str | None:
    """Ảnh tốt nhất sẵn có: ảnh riêng của biến thể > ảnh khớp màu trong gallery > ảnh sản phẩm cha.

    Store API có thể trả ảnh cha cho biến thể không có ảnh riêng; vì vậy khi biết màu, ưu tiên ảnh mà
    tên/alt/tên tệp nhắc đúng màu đó thay vì ảnh đầu tiên (thường là màu khác).
    """
    own, shared = _objects(item.get("images")), _objects(parent.get("images"))
    # So URL src thay vì toàn bộ metadata: API có thể đổi id/name/alt của cùng một ảnh thừa hưởng.
    shared_sources = {_image_identity(obj.get("src")) for obj in shared if _url(obj.get("src"), shop)}
    for obj in own:
        if (url := _url(obj.get("src"), shop)) and _image_identity(obj.get("src")) not in shared_sources:
            return url
    # Giữ metadata cha khi cùng src có metadata khác để vẫn so được màu trong alt/name.
    pool = [*own, *(obj for obj in shared if obj not in own)]
    usable = [(obj, url) for obj in pool if (url := _url(obj.get("src"), shop))]
    if not usable:
        return None
    wanted = normalize(color_label or "")
    if wanted:
        for obj, url in usable:
            filename = urlsplit(url).path.rsplit("/", 1)[-1]
            label = normalize(f"{_text(obj.get('name'))} {_text(obj.get('alt'))} {filename}")
            if re.search(rf"\b{re.escape(wanted)}\b", label):
                return url
    return usable[0][1]


def _offer(shop: Shop, parent: dict, item: dict, choice: dict | None) -> Offer | None:
    product_id, item_id = _id(parent.get("id")), _id(item.get("id"))
    title, url, price = _text(parent.get("name")), _url(item.get("permalink"), shop, product=True), _price(item)
    if not product_id or not item_id or not title or not url or price is None:
        return None
    color, color_label, size = _options(parent, choice or {})
    image = _image(shop, item, parent, color_label if color else None)
    available = _availability(item)
    count = item.get("low_stock_remaining")
    stock = {size: 0} if size and available is False else None
    if size and available is True and type(count) is int and count > 0:
        stock = {size: count}
    # Sản phẩm cha có lựa chọn không xác minh được SKU, kể cả khi shop báo còn hàng chung.
    if choice is None and parent.get("has_options") is not False and available is True:
        available = None
    return Offer(
        offer_id=f"{shop.key}-{product_id}" + (f"-{item_id}" if choice is not None else ""),
        product_id=f"{shop.key}-{product_id}", shop_id=shop.key, shop_name=shop.name,
        title=title, url=url, image_url=image, color=color, color_label=color_label,
        category=classify(normalize(title)), price_vnd=price, variant_size=size,
        in_stock=available, stock_by_size=stock, source="woocommerce", checked_at=datetime.now(VN),
    )


class WooCommerceCatalog:
    def __init__(self, fetch: Callable[[Shop, str], object] = read_json,
                 clock: Callable[[], float] = monotonic) -> None:
        self._fetch = fetch
        self._clock = clock
        self._cache: dict[tuple[str, str | None, str | None], tuple[float, list[Offer]]] = {}
        self._cache_lock = Lock()
        self._cache_versions = dict.fromkeys((shop.key for shop in SHOPS), 0)

    def _collection(self, shop: Shop, **params: str | int) -> list[dict]:
        data = self._fetch(shop, "?" + urlencode(params))
        if not isinstance(data, list):
            raise CatalogUnavailable
        return _objects(data)

    def _from_shop(self, shop: Shop, intent: ShoppingIntent) -> list[Offer]:
        # Chỉ search được cache ~60 giây theo (shop, truy vấn); recheck (get_offer) luôn đọc mới.
        key = shop.key, intent.category, intent.color
        for _ in range(2):
            now = self._clock()
            with self._cache_lock:
                hit = self._cache.get(key)
                if hit and now - hit[0] < SEARCH_TTL:
                    return [offer.model_copy(deep=True) for offer in hit[1]]
                version = self._cache_versions[shop.key]
            offers = self._read_shop(shop, intent)
            with self._cache_lock:
                if version != self._cache_versions[shop.key]:
                    continue
                if len(self._cache) >= CACHE_LIMIT:
                    self._cache = {k: v for k, v in self._cache.items() if now - v[0] < SEARCH_TTL}
                    if len(self._cache) >= CACHE_LIMIT:
                        self._cache.clear()
                self._cache[key] = now, [offer.model_copy(deep=True) for offer in offers]
                return offers
        raise CatalogUnavailable

    def _invalidate_after_recheck(self, shop: Shop, offer_id: str, fresh: Offer | None) -> None:
        with self._cache_lock:
            self._cache_versions[shop.key] += 1
            for key, (_, offers) in list(self._cache.items()):
                if key[0] != shop.key:
                    continue
                cached = next((offer for offer in offers if offer.offer_id == offer_id), None)
                if cached is not None:
                    if fresh is None or fresh != cached.model_copy(update={"checked_at": fresh.checked_at}):
                        del self._cache[key]
                elif (
                    fresh is not None and fresh.image_url
                    and (key[1] is None or key[1] == fresh.category)
                    and (key[2] is None or fresh.color is None or key[2] == fresh.color)
                ):
                    # SKU mới đổi màu hoặc danh mục có thể xuất hiện trong một truy vấn trước đó rỗng.
                    del self._cache[key]

    def _read_shop(self, shop: Shop, intent: ShoppingIntent) -> list[Offer]:
        params: dict[str, str | int] = {"per_page": PAGE_SIZE}
        if shop.key == "polido":
            category = {"ao_so_mi": 285, "quan_tay": 197, "quan_jean": 226}.get(intent.category)
            if category is not None:
                params = {"category": category, **params}
        parents = self._collection(shop, **params)
        offers = []
        selected: dict[int, tuple[dict, dict]] = {}
        for parent in parents:
            category = classify(normalize(_text(parent.get("name"))))
            if intent.category is not None and category != intent.category:
                continue
            if parent.get("type") == "simple":
                if (offer := _offer(shop, parent, parent, None)) and offer.image_url:
                    offers.append(offer)
            elif parent.get("type") == "variable":
                for choice in _objects(parent.get("variations")):
                    if not (variant_id := _id(choice.get("id"))):
                        continue
                    color, _, _ = _options(parent, choice)
                    if intent.color is None or color is None or color == intent.color:
                        selected[variant_id] = parent, choice
                    if len(selected) >= VARIANT_LIMIT:
                        break
            if len(selected) >= VARIANT_LIMIT:
                break
        if selected:
            variants = self._collection(shop, type="variation", include=",".join(map(str, selected)),
                                        per_page=len(selected))
            for variant in variants:
                entry = selected.get(_id(variant.get("id")))
                if (entry and variant.get("type") == "variation"
                        and _id(variant.get("parent")) == _id(entry[0].get("id"))):
                    if (offer := _offer(shop, entry[0], variant, entry[1])) and offer.image_url:
                        offers.append(offer)
        return offers

    def search(self, intent: ShoppingIntent) -> tuple[list[Offer], list[str]]:
        stores = [shop for shop in SHOPS if intent.category is None or intent.category in shop.categories]
        offers, unavailable = [], []
        with ThreadPoolExecutor(max_workers=len(SHOPS)) as pool:
            requests = [(shop, pool.submit(self._from_shop, shop, intent)) for shop in stores]
            for shop, result in requests:
                try:
                    offers.extend(result.result())
                except CatalogUnavailable:
                    unavailable.append(shop.name)
        return offers, unavailable

    def get_offer(self, offer_id: str) -> Offer | None:
        match = re.fullmatch(r"(polido|myo|elly)-([1-9][0-9]{0,11})(?:-([1-9][0-9]{0,11}))?", offer_id)
        if not match:
            return None
        key, product, sku = match.groups()
        shop = next(shop for shop in SHOPS if shop.key == key)
        offer = self._read_offer(shop, product, sku)
        self._invalidate_after_recheck(shop, offer_id, offer)
        return offer

    def _read_offer(self, shop: Shop, product: str, sku: str | None) -> Offer | None:
        if sku:
            # Hai GET song song để lấy metadata sản phẩm và giá/tồn kho mới của đúng SKU.
            with ThreadPoolExecutor(max_workers=2) as pool:
                parent_request = pool.submit(self._fetch, shop, "/" + product)
                variant_request = pool.submit(self._fetch, shop, "/" + sku)
                parent, variant = parent_request.result(), variant_request.result()
            if not isinstance(parent, dict) or not isinstance(variant, dict):
                return None
            if (_id(parent.get("id")) != int(product) or parent.get("type") != "variable"
                    or _id(variant.get("id")) != int(sku) or variant.get("type") != "variation"
                    or _id(variant.get("parent")) != int(product)):
                return None
            choice = next((c for c in _objects(parent.get("variations")) if _id(c.get("id")) == int(sku)), None)
            return _offer(shop, parent, variant, choice) if choice else None
        parent = self._fetch(shop, "/" + product)
        if isinstance(parent, dict) and parent.get("id") == int(product) and parent.get("type") == "simple":
            return _offer(shop, parent, parent, None)
        return None
