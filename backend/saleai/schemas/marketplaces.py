"""Dữ liệu cho trợ giúp mở sàn; tiền do người dùng nhập, không xác minh từ sàn."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from saleai.schemas.shop import Category, Color

Marketplace = Literal["shopee", "tiktok_shop"]
LinkKind = Literal["product_page", "shared_link"]
BudgetStatus = Literal["pass", "fail", "unverified"]
MoneyVnd = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MarketplaceCandidateInput(_Model):
    url: str = Field(min_length=1, max_length=2048)
    price_vnd: MoneyVnd | None = None
    shipping_fee_vnd: MoneyVnd | None = None


class MarketplacePrepareRequest(_Model):
    category: Category | None = None
    color: Color | None = None
    budget_max_vnd: MoneyVnd | None = None
    candidates: list[MarketplaceCandidateInput] = Field(default_factory=list, max_length=5)


class MarketplaceDestination(_Model):
    marketplace: Marketplace
    url: str


class MarketplaceCandidate(_Model):
    marketplace: Marketplace
    open_url: str
    link_kind: LinkKind
    price_vnd: MoneyVnd | None
    shipping_fee_vnd: MoneyVnd | None
    total_vnd: int | None
    budget_status: BudgetStatus


class MarketplacePrepareResponse(_Model):
    search_term: str
    destinations: list[MarketplaceDestination]
    candidates: list[MarketplaceCandidate]
    recommended_index: int | None
