from fastapi import APIRouter, Request

from saleai.schemas.shop import RecheckRequest, RecheckResponse, SearchRequest, SearchResponse

router = APIRouter(prefix="/shop")


@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, request: Request) -> SearchResponse:
    return request.app.state.shop.search(body)


@router.post("/offers/{offer_id}/recheck", response_model=RecheckResponse)
async def recheck(offer_id: str, body: RecheckRequest, request: Request) -> RecheckResponse:
    return await request.app.state.shop.recheck(offer_id, body)
