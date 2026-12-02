"""Cửa hàng local, chỉ bật với DEMO_MODE=1 và catalog/AI mock."""

from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from saleai.config import today
from saleai.core import storefront, trust
from saleai.schemas.shop import Fit, Measurements, Offer


def require_demo(request: Request, response: Response) -> None:
    config = request.app.state.settings
    if not config.demo_mode or config.ai_mode != "mock" or config.catalog_mode != "mock":
        raise HTTPException(404, "Không tìm thấy cửa hàng mô phỏng.")
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/demo-store", dependencies=[Depends(require_demo)])
ASSETS = Path(__file__).resolve().parents[1] / "static" / "demo-store"


class FitProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    chest_cm: float = Field(gt=0, lt=250, repr=False)
    shoulder_cm: float | None = Field(default=None, gt=0, lt=100, repr=False)
    fit: Fit

    def measurements(self) -> Measurements:
        return Measurements(chest_cm=self.chest_cm, shoulder_cm=self.shoulder_cm)


class OfferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    offer_id: str = Field(min_length=1, max_length=160)


class FitRequest(OfferRequest):
    fit_profile: FitProfile


class QuoteRequest(OfferRequest):
    size: str = Field(min_length=1, max_length=20)
    budget_max_vnd: int | None = Field(default=None, ge=0)
    fit_profile: FitProfile | None = None


class ConfirmRequest(QuoteRequest):
    expected_total_vnd: int = Field(ge=0)
    expected_price_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    offer_ids: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(min_length=2, max_length=3)
    size: str | None = Field(default=None, min_length=1, max_length=20)
    fit_profile: FitProfile | None = None
    priority: storefront.ComparePriority = "total"

    @field_validator("offer_ids")
    @classmethod
    def distinct_offers(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Chọn các biến thể khác nhau để so sánh.")
        return value

    @model_validator(mode="after")
    def one_sizing_mode(self) -> "CompareRequest":
        if (self.size is None) == (self.fit_profile is None):
            raise ValueError("Chọn size thủ công hoặc số đo, không dùng đồng thời.")
        return self


def find_offer(offers: list[Offer], offer_id: str) -> Offer:
    offer = next((item for item in offers if item.offer_id == offer_id), None)
    if offer is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")
    return offer


def require_fit_category(offer: Offer) -> None:
    if offer.category not in storefront.FIT_CATEGORIES:
        raise HTTPException(422, "Thử size theo vòng ngực chỉ áp dụng cho sơ mi và áo thun.")


def make_quote(body: QuoteRequest, request: Request) -> dict:
    offers = request.app.state.shop.adapter.list_offers(today())
    offer = find_offer(offers, body.offer_id)
    if body.size not in storefront.sizes(offer):
        raise HTTPException(422, "Hãy chọn size có trong sản phẩm.")
    profile = body.fit_profile
    if profile is not None:
        require_fit_category(offer)
    return storefront.quote(
        offer, body.size, body.budget_max_vnd, trust.category_medians(offers).get(offer.category),
        measurements=profile.measurements() if profile is not None else None,
        fit=profile.fit if profile is not None else None,
    )


@router.get("", include_in_schema=False)
@router.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-store"})


@router.get("/app.js", include_in_schema=False)
def script() -> FileResponse:
    return FileResponse(ASSETS / "app.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@router.get("/style.css", include_in_schema=False)
def stylesheet() -> FileResponse:
    return FileResponse(ASSETS / "style.css", media_type="text/css")


@router.get("/api/catalog")
def catalog(request: Request) -> dict:
    offers = request.app.state.shop.adapter.list_offers(today())
    medians = trust.category_medians(offers)
    return {"simulated": True, "products": [
        storefront.product(offer, medians.get(offer.category)) for offer in offers
    ]}


@router.post("/api/compare")
def compare(body: CompareRequest, request: Request) -> dict:
    offers = request.app.state.shop.adapter.list_offers(today())
    by_id = {offer.offer_id: offer for offer in offers}
    if any(offer_id not in by_id for offer_id in body.offer_ids):
        raise HTTPException(404, "Không tìm thấy một sản phẩm đã chọn.")
    selected = [by_id[offer_id] for offer_id in body.offer_ids]
    if body.fit_profile is not None:
        for offer in selected:
            require_fit_category(offer)
    elif not any(body.size in storefront.sizes(offer) for offer in selected):
        raise HTTPException(422, "Hãy chọn size xuất hiện trong các sản phẩm so sánh.")
    return storefront.compare(
        selected, body.size, body.priority, trust.category_medians(offers),
        measurements=body.fit_profile.measurements() if body.fit_profile is not None else None,
        fit=body.fit_profile.fit if body.fit_profile is not None else None,
    )


@router.post("/api/quote")
def quote(body: QuoteRequest, request: Request) -> dict:
    return make_quote(body, request)


@router.post("/api/fit")
def preview_fit(body: FitRequest, request: Request) -> dict:
    offers = request.app.state.shop.adapter.list_offers(today())
    offer = find_offer(offers, body.offer_id)
    require_fit_category(offer)
    return storefront.fit_preview(offer, body.fit_profile.measurements(), body.fit_profile.fit)


@router.post("/api/confirm")
def confirm(body: ConfirmRequest, request: Request) -> dict:
    result = make_quote(body, request)
    if result["total_vnd"] != body.expected_total_vnd:
        raise HTTPException(409, "Giá đã thay đổi. Hãy kiểm tra đơn lại.")
    if body.expected_price_fingerprint != result["price_fingerprint"]:
        raise HTTPException(409, "Chi tiết giá hoặc ưu đãi đã thay đổi. Hãy kiểm tra đơn lại.")
    if not result["can_confirm"]:
        raise HTTPException(409, "Chưa đủ điều kiện xác nhận. Hãy kiểm tra phiếu mua.")
    return {"order_id": "DEMO-" + uuid4().hex[:10].upper(), "quote": result, "simulated": True}
