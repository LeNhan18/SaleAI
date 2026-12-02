"""Trang ghép bộ dùng chung catalog và cổng bật Chợ Mây."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from saleai.config import today
from saleai.core.outfit import OutfitPlan, plan
from saleai.routers.storefront import ASSETS, require_demo

router = APIRouter(prefix="/demo-store", dependencies=[Depends(require_demo)])


class OutfitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    top_category: Literal["ao_so_mi", "ao_thun"]
    top_size: str = Field(min_length=1, max_length=20)
    bottom_category: Literal["quan_tay", "quan_jean"]
    bottom_size: str = Field(min_length=1, max_length=20)
    budget_max_vnd: int = Field(ge=0, le=999_999_999)


@router.get("/outfit", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(ASSETS / "outfit.html", headers={"Cache-Control": "no-store"})


@router.get("/outfit.js", include_in_schema=False)
def script() -> FileResponse:
    return FileResponse(ASSETS / "outfit.js", media_type="text/javascript")


@router.post("/api/outfit", response_model=OutfitPlan)
def build_outfit(body: OutfitRequest, request: Request) -> OutfitPlan:
    offers = request.app.state.shop.adapter.list_offers(today())
    return plan(offers, body.top_category, body.top_size, body.bottom_category, body.bottom_size, body.budget_max_vnd)
