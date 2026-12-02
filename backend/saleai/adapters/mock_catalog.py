"""Catalog hư cấu; mỗi màu là một offer, drift chỉ tồn tại trong RAM."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from threading import RLock

from saleai.config import settings
from saleai.schemas.shop import Offer

VN = timezone(timedelta(hours=7))


class MockMarketplaceAdapter:
    def __init__(self, catalog_dir: Path | None = None) -> None:
        directory = catalog_dir or settings.catalog_dir
        self._shops = {s["shop_id"]: s for s in json.loads((directory / "shops.json").read_text(encoding="utf-8"))}
        self._products = json.loads((directory / "products.json").read_text(encoding="utf-8"))
        self._drift: dict[str, dict] = {}
        self._lock = RLock()

    def list_offers(self, today: date) -> list[Offer]:
        offers = []
        with self._lock:
            drift = deepcopy(self._drift)
            checked_at = datetime.now(VN)
        for product in self._products:
            for variant in product["variants"]:
                data = {k: v for k, v in product.items() if k not in {"variants", "eta_days"}}
                data.update(variant)
                data["offer_id"] = product["product_id"] + "-" + variant["color"].replace("_", "")
                data["shop_name"] = self._shops[product["shop_id"]]["shop_name"]
                data["url"] = "https://example.com/saleai-demo/" + product["product_id"]
                days = product.get("eta_days")
                data["eta_from"] = today + timedelta(days=days[0]) if days and days[0] is not None else None
                data["eta_to"] = today + timedelta(days=days[1]) if days and days[1] is not None else None
                data["checked_at"] = checked_at
                override = drift.get(data["offer_id"], {})
                if "price_vnd" in override:
                    data["price_vnd"] = override["price_vnd"]
                if "stock_by_size" in override:
                    data["stock_by_size"] = {**(data.get("stock_by_size") or {}), **override["stock_by_size"]}
                offers.append(Offer.model_validate(data))
        return offers

    def get_offer(self, offer_id: str, today: date) -> Offer | None:
        return next((o for o in self.list_offers(today) if o.offer_id == offer_id), None)

    def drift(self, offer_id: str, today: date, *, price_vnd: int | None = None,
              stock_by_size: dict[str, int] | None = None) -> None:
        with self._lock:
            offer = self.get_offer(offer_id, today)
            if offer is None:
                raise KeyError(offer_id)
            candidate = offer.model_dump()
            if price_vnd is not None:
                candidate["price_vnd"] = price_vnd
            if stock_by_size is not None:
                if any(n < 0 for n in stock_by_size.values()):
                    raise ValueError("Tồn kho không hợp lệ")
                candidate["stock_by_size"] = {**(offer.stock_by_size or {}), **stock_by_size}
            Offer.model_validate(candidate)
            override = self._drift.setdefault(offer_id, {})
            if price_vnd is not None:
                override["price_vnd"] = price_vnd
            if stock_by_size is not None:
                override["stock_by_size"] = {**override.get("stock_by_size", {}), **stock_by_size}

    def reset(self) -> None:
        with self._lock:
            self._drift.clear()
