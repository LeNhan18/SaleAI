import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request

from saleai.ai.errors import AIUnavailable
from saleai.schemas.shop import (
    IntentRequest,
    IntentResponse,
    OrderPrepareRequest,
    OrderPrepareResponse,
    RecheckRequest,
    RecheckResponse,
    SearchRequest,
    SearchResponse,
)
from saleai.services import intent, profiles
from saleai.services.auth import optional_identity
from saleai.services.ratelimit import rate_limit

router = APIRouter(prefix="/shop", dependencies=[Depends(rate_limit)])


def shopping_context(request: Request):
    identity = optional_identity(request, mutation=True)
    if identity is None:
        return None, {}
    epoch = request.app.state.shop.begin_account_request(identity.user_id)
    profile = request.app.state.accounts.get_profile_as_shop(identity.user_id)
    return identity, {"profile_override": profile, "cache_namespace": f"account:{identity.user_id}",
                      "cache_epoch": epoch}


@router.post("/intent", response_model=IntentResponse)
def parse_intent(body: IntentRequest, request: Request) -> IntentResponse:
    identity, context = shopping_context(request)
    profile = (context["profile_override"] if identity is not None
               else profiles.get(request.app.state.engine, body.anon_id))
    try:
        return intent.parse(body, profile, request.app.state.settings)
    except AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, request: Request) -> SearchResponse:
    identity, context = shopping_context(request)
    result = request.app.state.shop.search(body, **context)
    if identity is not None:
        request.app.state.accounts.record_search(
            identity.user_id, result.intent, idempotency_key=request.headers.get("Idempotency-Key"),
            session_token=identity.raw_token,
        )
    return result


@router.post("/offers/{offer_id}/recheck", response_model=RecheckResponse)
async def recheck(offer_id: str, body: RecheckRequest, request: Request) -> RecheckResponse:
    identity, context = await asyncio.to_thread(shopping_context, request)
    result = await request.app.state.shop.recheck(offer_id, body, **context)
    if identity is not None:
        await asyncio.to_thread(optional_identity, request, mutation=True)
    return result


@router.post("/order/prepare", response_model=OrderPrepareResponse)
async def prepare_order(body: OrderPrepareRequest, request: Request) -> OrderPrepareResponse:
    identity, context = await asyncio.to_thread(shopping_context, request)
    service = request.app.state.shop
    result = await service.prepare_order(body, **context)
    if identity is not None:
        reference = service.history_reference(body.offer_id, RecheckRequest(
            intent=body.intent, anon_id=body.anon_id, temp_profile=body.temp_profile, size=body.size,
        ), **context)
        if reference is None:
            raise HTTPException(409, "Hồ sơ vừa thay đổi. Bạn tìm lại trước khi lưu lịch sử mua nhé.")
        offer, normalized_intent = reference
        await asyncio.to_thread(
            request.app.state.accounts.record_prepared, identity.user_id, offer.offer_id, offer.shop_id,
            offer.source, result.order.size, normalized_intent,
            idempotency_key=request.headers.get("Idempotency-Key"),
            session_token=identity.raw_token,
        )
    return result
