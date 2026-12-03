from __future__ import annotations

import asyncio
from collections import OrderedDict
from datetime import date, datetime
from hashlib import sha256
from threading import RLock
from time import monotonic

from fastapi import HTTPException
from sqlalchemy import Engine

from saleai.adapters.mock_catalog import VN, MockMarketplaceAdapter
from saleai.adapters.woocommerce import WooCommerceCatalog
from saleai.config import Settings, settings, today
from saleai.core import rank, recheck, total, trust
from saleai.core.intent import finalize
from saleai.schemas.shop import (
    Offer,
    OrderPrepareRequest,
    OrderPrepareResponse,
    PreparedOrder,
    Profile,
    RankedOffer,
    RecheckRequest,
    RecheckResponse,
    SearchRequest,
    SearchResponse,
    ShoppingIntent,
)
from saleai.services import profiles, semantic, summary

ORDER_NOTE = "Thanh toán MoMo trong bản demo là mô phỏng, không trừ tiền."
NOTE_LIVE = "Shop chưa công bố phí ship qua API; bạn xác nhận phí ship và thanh toán trên trang shop."
NOTE_FAILED = "Mẫu này không còn đạt điều kiện của bạn nên chưa thể chuẩn bị thanh toán."
NOTE_UNAVAILABLE = "Chưa kiểm tra lại được dữ kiện của shop nên chưa chuẩn bị thanh toán."
NOTE_NO_TOTAL = "Chưa xác minh phí ship nên chưa chuẩn bị thanh toán."
NOTE_UNKNOWN_STOCK = "Chưa xác minh tồn kho đúng màu và size nên chưa chuẩn bị thanh toán."


class ShopService:
    timeout = 3.0
    snapshot_ttl = 300.0
    snapshot_limit = 512

    def __init__(self, adapter: MockMarketplaceAdapter, engine: Engine, config: Settings = settings,
                 catalog: WooCommerceCatalog | None = None) -> None:
        self.adapter = adapter
        self.engine = engine
        self.config = config
        self.catalog = catalog
        self._snapshots: OrderedDict[tuple[str, str, str], tuple[float, RankedOffer]] = OrderedDict()
        self._epochs: OrderedDict[str, object] = OrderedDict()
        self._lock = RLock()

    @staticmethod
    def _owner(request: SearchRequest | RecheckRequest, cache_namespace: str | None = None) -> str | None:
        # The account namespace is supplied by a verified router, never from a public payload.
        if cache_namespace is not None:
            if not cache_namespace.startswith("account:"):
                raise ValueError("Invalid private cache namespace")
            return cache_namespace
        return f"guest:{request.anon_id}" if request.anon_id else None

    def profile(self, request: SearchRequest | RecheckRequest, *, profile_override: Profile | None = None,
                cache_namespace: str | None = None) -> tuple[Profile | None, str]:
        if request.intent.profile_mode == "temp":
            return request.temp_profile, "temp" if request.temp_profile else "none"
        # An account without measurements must not fall back to a caller-selected guest UUID.
        profile = profile_override if cache_namespace is not None else profiles.get(self.engine, request.anon_id)
        return profile, "self" if profile else "none"

    def normalize(self, intent: ShoppingIntent, profile: Profile | None, day: date) -> ShoppingIntent:
        return finalize(intent, profile, day)

    def _key(self, request: SearchRequest | RecheckRequest, intent: ShoppingIntent, offer_id: str,
             cache_namespace: str | None = None,
             ) -> tuple[str, str, str] | None:
        owner = self._owner(request, cache_namespace)
        if owner is None:
            return None
        payload = intent.model_dump_json(exclude={"deliver_by"})
        if request.temp_profile is not None:
            payload += request.temp_profile.model_dump_json()
        fingerprint = sha256(payload.encode()).hexdigest()
        return owner, fingerprint, offer_id

    def _epoch(self, anon_id: str | None) -> object | None:
        if anon_id is None:
            return None
        with self._lock:
            token = self._epochs.setdefault(anon_id, object())
            self._epochs.move_to_end(anon_id)
            while len(self._epochs) > self.snapshot_limit:
                self._epochs.popitem(last=False)
            return token

    def begin_account_request(self, user_id: str) -> object:
        token = self._epoch(f"account:{user_id}")
        assert token is not None
        return token

    def _request_epoch(self, request: SearchRequest | RecheckRequest, cache_namespace: str | None,
                       cache_epoch: object | None) -> object | None:
        if cache_namespace is None:
            return self._epoch(self._owner(request))
        owner = self._owner(request, cache_namespace)
        with self._lock:
            if cache_epoch is None or self._epochs.get(owner) is not cache_epoch:
                raise HTTPException(409, "Phiên hoặc hồ sơ vừa thay đổi. Bạn thử lại yêu cầu nhé.")
        return cache_epoch

    def _remember(self, request: SearchRequest | RecheckRequest, intent: ShoppingIntent,
                  result: RankedOffer, epoch: object | None, cache_namespace: str | None = None) -> None:
        key = self._key(request, intent, result.offer.offer_id, cache_namespace)
        if key is None:
            return
        with self._lock:
            if epoch is None or self._epochs.get(self._owner(request, cache_namespace)) is not epoch:
                return
            previous = self._snapshots.get(key)
            if (
                result.offer.source == "mock_catalog" and previous
                and previous[1].offer.checked_at > result.offer.checked_at
            ):
                return
            self._snapshots[key] = monotonic(), result.model_copy(deep=True)
            self._snapshots.move_to_end(key)
            while len(self._snapshots) > self.snapshot_limit:
                self._snapshots.popitem(last=False)

    def _previous(self, request: RecheckRequest, intent: ShoppingIntent, offer_id: str,
                  cache_namespace: str | None = None) -> RankedOffer | None:
        key = self._key(request, intent, offer_id, cache_namespace)
        with self._lock:
            entry = self._snapshots.get(key)
            if entry and monotonic() - entry[0] <= self.snapshot_ttl:
                return entry[1].model_copy(deep=True)
            if key is not None:
                self._snapshots.pop(key, None)
        return None

    def forget(self, anon_id: str) -> None:
        self._forget_namespace(f"guest:{anon_id}")

    def forget_account(self, user_id: str) -> None:
        self._forget_namespace(f"account:{user_id}")

    def _forget_namespace(self, owner: str) -> None:
        with self._lock:
            self._epochs.pop(owner, None)
            for key in list(self._snapshots):
                if key[0] == owner:
                    del self._snapshots[key]

    def search(self, request: SearchRequest, *, profile_override: Profile | None = None,
               cache_namespace: str | None = None, cache_epoch: object | None = None) -> SearchResponse:
        epoch = self._request_epoch(request, cache_namespace, cache_epoch)
        profile, used = self.profile(request, profile_override=profile_override, cache_namespace=cache_namespace)
        day = today()
        intent = self.normalize(request.intent, profile, day)
        if self.catalog:
            offers, unavailable = self.catalog.search(intent)
            if not offers and unavailable:
                raise HTTPException(503, "Tạm thời chưa lấy được sản phẩm từ shop. Bạn thử lại nhé.")
        else:
            offers, unavailable = self.adapter.list_offers(day), []
        results, rejected, relax = rank.run(offers, intent, profile)
        results = semantic.enrich(results, intent, self.config)
        for result in results + rejected:
            result.summary = summary.generate(result, self.config)
            self._remember(request, intent, result, epoch, cache_namespace)
        return SearchResponse(intent=intent, results=results, rejected=rejected, relax_suggestions=relax,
                              profile_used=used, checked_at=datetime.now(VN), unavailable_shops=unavailable)

    async def recheck(self, offer_id: str, request: RecheckRequest, *, profile_override: Profile | None = None,
                      cache_namespace: str | None = None, cache_epoch: object | None = None) -> RecheckResponse:
        epoch = self._request_epoch(request, cache_namespace, cache_epoch)
        profile, _ = self.profile(request, profile_override=profile_override, cache_namespace=cache_namespace)
        day = today()
        intent = self.normalize(request.intent, profile, day)
        previous = self._previous(request, intent, offer_id, cache_namespace)
        median = None
        try:
            if self.catalog:
                offer = await asyncio.wait_for(asyncio.to_thread(self.catalog.get_offer, offer_id), self.timeout)
            else:
                offers = await asyncio.wait_for(asyncio.to_thread(self.adapter.list_offers, day), self.timeout)
                offer = next((item for item in offers if item.offer_id == offer_id), None)
                if offer is not None:
                    median = trust.category_medians(offers).get(offer.category)
        except Exception:
            stale_offer = recheck.stale(previous, request.size) if previous else None
            return RecheckResponse(status="unavailable", result=stale_offer,
                                   open_url="", checked_at=datetime.now(VN))
        if offer is None:
            raise HTTPException(404, "Không tìm thấy sản phẩm.")
        result = rank.evaluate(offer, intent, profile, request.size, median)
        changes = recheck.compare(previous, result, request.size)
        result = recheck.describe_changes(result, changes)
        result = (await asyncio.to_thread(semantic.enrich, [result], intent, self.config))[0]
        result.summary = await asyncio.to_thread(summary.generate, result, self.config)
        self._remember(request, intent, result, epoch, cache_namespace)
        return RecheckResponse(status=recheck.status(result, changes), changes=changes, result=result,
                               open_url="" if trust.url_mismatch(offer) else offer.url, checked_at=datetime.now(VN))

    def history_reference(self, offer_id: str, request: RecheckRequest, *, profile_override: Profile | None = None,
                          cache_namespace: str | None = None,
                          cache_epoch: object | None = None) -> tuple[Offer, ShoppingIntent] | None:
        self._request_epoch(request, cache_namespace, cache_epoch)
        profile, _ = self.profile(request, profile_override=profile_override, cache_namespace=cache_namespace)
        intent = self.normalize(request.intent, profile, today())
        previous = self._previous(request, intent, offer_id, cache_namespace)
        return (previous.offer, intent) if previous is not None else None

    async def prepare_order(self, request: OrderPrepareRequest, *, profile_override: Profile | None = None,
                            cache_namespace: str | None = None,
                            cache_epoch: object | None = None) -> OrderPrepareResponse:
        """Chạy lại đúng luồng recheck rồi dựng phiếu đơn; mọi số lấy từ core, không có bước thanh toán."""
        checked = await self.recheck(request.offer_id, RecheckRequest(
            intent=request.intent, anon_id=request.anon_id, temp_profile=request.temp_profile, size=request.size,
        ), profile_override=profile_override, cache_namespace=cache_namespace, cache_epoch=cache_epoch)
        result = checked.result
        if result is None:
            raise HTTPException(503, "Chưa kiểm tra lại được shop lúc này. Bạn thử lại sau vài giây nhé.")
        offer = result.offer
        can_pay = recheck.can_prepare(result, checked.status)
        if checked.status == "no_longer_fits" or any(check.status == "fail" for check in result.checks):
            note = NOTE_FAILED
        elif checked.status == "unavailable":
            note = NOTE_UNAVAILABLE
        elif offer.source == "woocommerce":
            note = NOTE_LIVE
        elif result.total_vnd is None:
            note = NOTE_NO_TOTAL
        elif not can_pay:
            note = NOTE_UNKNOWN_STOCK
        else:
            note = ORDER_NOTE
        applied = total.breakdown(offer)
        discount = applied.verified_discount_vnd if applied is not None else offer.verified_discount_vnd
        voucher = applied.momo_voucher_vnd if applied is not None else offer.momo_voucher_vnd
        if applied is None and (discount or voucher):
            note += " Ưu đãi trên phiếu là mệnh giá. Chưa xác minh phần được trừ."
        elif (discount, voucher) != (offer.verified_discount_vnd, offer.momo_voucher_vnd):
            note += " Ưu đãi được áp dụng tối đa bằng số tiền phải trả."
        order = PreparedOrder(
            offer_id=offer.offer_id, title=offer.title, shop_name=offer.shop_name, color_label=offer.color_label,
            size=request.size or result.recommended_size or offer.variant_size,
            price_vnd=offer.price_vnd, shipping_fee_vnd=offer.shipping_fee_vnd,
            verified_discount_vnd=discount, momo_voucher_vnd=voucher,
            total_vnd=result.total_vnd, eta_from=offer.eta_from, eta_to=offer.eta_to, return_days=offer.return_days,
            open_url=checked.open_url,
        )
        return OrderPrepareResponse(recheck_status=checked.status, order=order, checks=result.checks,
                                    can_pay=can_pay, note=note)
