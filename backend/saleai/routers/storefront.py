"""Cửa hàng local, chỉ bật với DEMO_MODE=1 và catalog/AI mock."""

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from saleai.config import today
from saleai.core import storefront


def require_demo(request: Request) -> None:
    config = request.app.state.settings
    if not config.demo_mode or config.ai_mode != "mock" or config.catalog_mode != "mock":
        raise HTTPException(404, "Không tìm thấy cửa hàng mô phỏng.")


router = APIRouter(prefix="/demo-store", dependencies=[Depends(require_demo)])
ASSETS = Path(__file__).resolve().parents[1] / "static" / "demo-store"


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    offer_id: str = Field(min_length=1, max_length=160)
    size: str = Field(min_length=1, max_length=20)
    budget_max_vnd: int | None = Field(default=None, ge=0)


class ConfirmRequest(QuoteRequest):
    expected_total_vnd: int = Field(ge=0)


def make_quote(body: QuoteRequest, request: Request) -> dict:
    offer = request.app.state.shop.adapter.get_offer(body.offer_id, today())
    if offer is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    if body.size not in storefront.product(offer)["sizes"]:
        raise HTTPException(422, "Hãy chọn size có trong sản phẩm.")
    return storefront.quote(offer, body.size, body.budget_max_vnd)


@router.get("", include_in_schema=False)
@router.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-store"})


@router.get("/app.js", include_in_schema=False)
def script() -> FileResponse:
    return FileResponse(ASSETS / "app.js", media_type="text/javascript")


@router.get("/style.css", include_in_schema=False)
def stylesheet() -> FileResponse:
    return FileResponse(ASSETS / "style.css", media_type="text/css")


@router.get("/api/catalog")
def catalog(request: Request) -> dict:
    offers = request.app.state.shop.adapter.list_offers(today())
    return {"simulated": True, "products": [storefront.product(offer) for offer in offers]}


@router.post("/api/quote")
def quote(body: QuoteRequest, request: Request) -> dict:
    return make_quote(body, request)


@router.post("/api/confirm")
def confirm(body: ConfirmRequest, request: Request) -> dict:
    result = make_quote(body, request)
    if result["total_vnd"] != body.expected_total_vnd:
        raise HTTPException(409, "Giá đã thay đổi. Hãy kiểm tra đơn lại.")
    if not result["can_confirm"]:
        raise HTTPException(409, "Chưa đủ điều kiện xác nhận. Hãy kiểm tra giá, phí ship và tồn kho.")
    return {"order_id": "DEMO-" + uuid4().hex[:10].upper(), "quote": result, "simulated": True}
