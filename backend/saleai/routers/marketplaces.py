from fastapi import APIRouter, Depends, HTTPException

from saleai.core.marketplaces import prepare
from saleai.schemas.marketplaces import MarketplacePrepareRequest, MarketplacePrepareResponse
from saleai.services.ratelimit import rate_limit

router = APIRouter(prefix="/shop/marketplaces", dependencies=[Depends(rate_limit)])


@router.post("/prepare", response_model=MarketplacePrepareResponse)
def prepare_marketplaces(body: MarketplacePrepareRequest) -> MarketplacePrepareResponse:
    """Tìm lối vào sàn hoặc so tổng tiền của các link sản phẩm người dùng đã chọn."""
    try:
        return prepare(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
