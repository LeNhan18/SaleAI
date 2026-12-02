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
from saleai.services.ratelimit import rate_limit

router = APIRouter(prefix="/shop", dependencies=[Depends(rate_limit)])


@router.post("/intent", response_model=IntentResponse)
def parse_intent(body: IntentRequest, request: Request) -> IntentResponse:
    profile = profiles.get(request.app.state.engine, body.anon_id)
    try:
        return intent.parse(body, profile, request.app.state.settings)
    except AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, request: Request) -> SearchResponse:
    return request.app.state.shop.search(body)


@router.post("/offers/{offer_id}/recheck", response_model=RecheckResponse)
async def recheck(offer_id: str, body: RecheckRequest, request: Request) -> RecheckResponse:
    return await request.app.state.shop.recheck(offer_id, body)


@router.post("/order/prepare", response_model=OrderPrepareResponse)
async def prepare_order(body: OrderPrepareRequest, request: Request) -> OrderPrepareResponse:
    return await request.app.state.shop.prepare_order(body)
