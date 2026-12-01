from fastapi import APIRouter, HTTPException, Request

from saleai.config import today
from saleai.schemas.shop import DriftRequest

router = APIRouter(prefix="/shop/demo")


@router.post("/drift")
def drift(body: DriftRequest, request: Request) -> dict[str, bool]:
    if not request.app.state.settings.demo_mode or request.app.state.settings.catalog_mode == "live":
        raise HTTPException(404, "Không tìm thấy chức năng.")
    adapter = request.app.state.shop.adapter
    if body.reset:
        adapter.reset()
    elif body.offer_id:
        try:
            adapter.drift(body.offer_id, today(), price_vnd=body.price_vnd, stock_by_size=body.stock_by_size)
        except KeyError:
            raise HTTPException(404, "Không tìm thấy sản phẩm.") from None
        except ValueError:
            raise HTTPException(422, "Giá hoặc tồn kho không hợp lệ.") from None
    else:
        raise HTTPException(422, "Chưa chọn sản phẩm.")
    return {"ok": True}
