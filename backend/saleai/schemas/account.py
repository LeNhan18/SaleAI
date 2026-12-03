"""DTO tài khoản; không có anon_id hay dữ liệu sản phẩm được chụp lại."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from saleai.core.account import MAX_MONEY_VND
from saleai.schemas.shop import Fit, Measurements, ShoppingIntent

Money = Annotated[int, Field(strict=True, ge=0, le=MAX_MONEY_VND)]
Username = Annotated[str, StringConstraints(strict=True, pattern=r"^[a-z0-9_.-]{3,32}$")]


class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(DTO):
    username: Username
    password: str = Field(strict=True, min_length=15, max_length=128, repr=False)

    @field_validator("username", mode="before")
    @classmethod
    def lowercase_username(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def password_byte_limit(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 512:
            raise ValueError("Mật khẩu quá dài.")
        return value


class User(DTO):
    id: str
    username: str
    created_at: datetime


class SessionView(DTO):
    user: User | None = None
    csrf_token: str | None = None


class AccountProfileInput(DTO):
    measurements: Measurements = Field(default_factory=Measurements)
    fit_pref: Fit | None = None
    region: str | None = Field(default=None, max_length=40)
    default_budget_vnd: Money | None = None


class AccountProfile(AccountProfileInput):
    updated_at: datetime | None = None


class BalanceInput(DTO):
    balance_vnd: Money


class BalanceView(DTO):
    balance_vnd: Money | None = None
    currency: Literal["VND"] = "VND"
    source: Literal["self_reported"] = "self_reported"
    updated_at: datetime | None = None


class DeleteAccount(DTO):
    password: str = Field(strict=True, min_length=15, max_length=128, repr=False)

    @field_validator("password")
    @classmethod
    def password_byte_limit(cls, value: str) -> str:
        return Credentials.password_byte_limit(value)


class Deleted(DTO):
    deleted: Literal[True] = True


class SearchHistoryItem(DTO):
    id: str
    created_at: datetime
    intent: ShoppingIntent


class SearchHistoryPage(DTO):
    items: list[SearchHistoryItem]
    next_cursor: str | None = None


class PurchaseHistoryItem(DTO):
    id: str
    created_at: datetime
    updated_at: datetime
    offer_id: str
    shop_id: str
    source: Literal["mock_catalog", "woocommerce"]
    selected_size: str | None = None
    state: Literal["prepared", "self_reported_purchased"] = "prepared"
    intent: ShoppingIntent
    paid_vnd: Money | None = None


class PurchaseHistoryPage(DTO):
    items: list[PurchaseHistoryItem]
    next_cursor: str | None = None


class PurchaseUpdate(DTO):
    state: Literal["self_reported_purchased"]
    paid_vnd: Money | None = None
