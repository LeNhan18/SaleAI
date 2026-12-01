"""Schema I/O API — khớp 1:1 với docs/api-contract.md v1.0 và frontend/lib/api.ts."""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Category = Literal["ao_so_mi", "ao_thun", "quan_tay", "quan_jean", "vay", "tui_xach", "khac"]
Color = Literal["trang", "den", "xanh_nhat", "xanh_navy", "xam", "be", "hong", "khac"]
UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
AnonId = Annotated[str, StringConstraints(pattern=UUID_PATTERN)]
Fit = Literal["om", "regular", "rong"]
ProfileMode = Literal["self", "temp"]
CheckName = Literal["budget", "size", "stock", "delivery", "color", "category", "trust"]
CheckStatus = Literal["pass", "fail", "unverified"]
CheckReason = Literal[
    "ok", "over_budget", "no_budget", "no_size_chart", "no_measurements", "size_not_found",
    "out_of_stock", "stock_unknown", "late", "may_be_late", "eta_unknown", "no_deadline",
    "color_mismatch", "color_unknown", "category_mismatch", "price_anomaly", "low_reviews", "url_mismatch",
]
IntentField = Literal[
    "category", "occasion", "keywords", "color", "budget_max_vnd", "deadline", "fit",
    "material_avoid", "profile_mode", "save_profile",
]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeadlineSpec(_Model):
    kind: Literal["weekday", "date", "days"]
    weekday: int | None = Field(default=None, ge=0, le=6)
    inclusive: bool = False
    date: dt.date | None = None
    days: int | None = Field(default=None, ge=0, le=60)


class ShoppingIntent(_Model):
    category: Category | None = None
    occasion: str | None = Field(default=None, max_length=40)
    keywords: list[str] = Field(default_factory=list, max_length=10)
    color: Color | None = None
    budget_max_vnd: int | None = Field(default=None, ge=0)
    deadline: DeadlineSpec | None = None
    deliver_by: dt.date | None = None  # backend tính từ deadline + hôm nay; LLM không điền
    fit: Fit | None = None
    material_avoid: list[str] = Field(default_factory=list, max_length=10)
    profile_mode: ProfileMode = "self"
    save_profile: bool = False
    inferred_fields: list[IntentField] = Field(default_factory=list)


class IntentDelta(_Model):
    set: dict[IntentField, object] = Field(default_factory=dict)
    unset: list[IntentField] = Field(default_factory=list)


class Measurements(_Model):
    chest_cm: float | None = Field(default=None, gt=0, lt=250)
    waist_cm: float | None = Field(default=None, gt=0, lt=250)
    shoulder_cm: float | None = Field(default=None, gt=0, lt=100)
    height_cm: float | None = Field(default=None, gt=0, lt=250)
    weight_kg: float | None = Field(default=None, gt=0, lt=300)


class Profile(_Model):
    anon_id: AnonId
    measurements: Measurements = Field(default_factory=Measurements)
    fit_pref: Fit | None = None
    region: str | None = Field(default=None, max_length=40)
    default_budget_vnd: int | None = Field(default=None, ge=0)
    updated_at: dt.datetime | None = None


class SizeRow(_Model):
    size: str = Field(max_length=8)
    chest_cm: float | None = None
    shoulder_cm: float | None = None
    length_cm: float | None = None
    waist_cm: float | None = None


class SizeChart(_Model):
    measure_type: Literal["garment", "body"]
    rows: list[SizeRow]


class Offer(_Model):
    offer_id: str
    product_id: str
    shop_id: str
    shop_name: str
    title: str
    url: str
    image_url: str | None = None
    color: Color | None
    color_label: str
    category: Category
    material: str | None = None
    price_vnd: int = Field(ge=0)
    shipping_fee_vnd: int | None = Field(default=None, ge=0)
    verified_discount_vnd: int = Field(default=0, ge=0)
    momo_voucher_vnd: int = Field(default=0, ge=0)
    eta_from: dt.date | None = None
    eta_to: dt.date | None = None
    stock_by_size: dict[str, int] | None = None
    variant_size: str | None = None
    in_stock: bool | None = None
    size_chart: SizeChart | None = None
    rating: float | None = Field(default=None, ge=0, le=5)
    review_count: int = Field(default=0, ge=0)
    return_days: int | None = Field(default=None, ge=0)
    source: Literal["mock_catalog", "woocommerce"] = "mock_catalog"
    checked_at: dt.datetime

    @model_validator(mode="after")
    def voucher_within_gross(self) -> Offer:
        if self.shipping_fee_vnd is not None and self.momo_voucher_vnd > self.price_vnd + self.shipping_fee_vnd:
            raise ValueError("Voucher không được vượt giá và phí giao hàng.")
        return self


class CheckResult(_Model):
    name: CheckName
    status: CheckStatus
    reason: CheckReason
    message: str
    numbers: dict[str, int | float | str | None] = Field(default_factory=dict)


class RankedOffer(_Model):
    offer: Offer
    total_vnd: int | None
    recommended_size: str | None
    checks: list[CheckResult]
    all_pass: bool
    score: float = Field(ge=0, le=1)
    reasons: list[str] = Field(default_factory=list)
    summary: str


class RelaxSuggestion(_Model):
    field: Literal["budget_max_vnd", "deliver_by"]
    new_value: int | dt.date
    label: str
    extra_results: int = Field(ge=0)


# ---- request / response ----
class TranscribeResponse(_Model):
    transcript: str
    duration_ms: int


class IntentRequest(_Model):
    text: str = Field(min_length=1, max_length=500)
    current: ShoppingIntent | None = None
    anon_id: AnonId | None = None


class IntentResponse(_Model):
    intent: ShoppingIntent
    mode: Literal["new", "delta"]
    changed_fields: list[str]
    needs_clarification: list[str] = Field(default_factory=list)


class SearchRequest(_Model):
    intent: ShoppingIntent
    anon_id: AnonId | None = None
    temp_profile: Profile | None = None


class SearchResponse(_Model):
    intent: ShoppingIntent
    results: list[RankedOffer] = Field(max_length=5)
    rejected: list[RankedOffer] = Field(max_length=5)
    relax_suggestions: list[RelaxSuggestion] = Field(default_factory=list)
    profile_used: Literal["self", "temp", "none"]
    checked_at: dt.datetime
    unavailable_shops: list[str] = Field(default_factory=list)


class RecheckRequest(_Model):
    intent: ShoppingIntent
    anon_id: AnonId | None = None
    temp_profile: Profile | None = None
    size: str | None = None


class FieldChange(_Model):
    field: str
    before: int | str | None
    after: int | str | None


class RecheckResponse(_Model):
    status: Literal["unchanged", "changed", "no_longer_fits", "unavailable"]
    changes: list[FieldChange] = Field(default_factory=list)
    result: RankedOffer | None
    open_url: str
    checked_at: dt.datetime


class DriftRequest(_Model):
    offer_id: str | None = None
    price_vnd: int | None = Field(default=None, ge=0)
    stock_by_size: dict[str, int] | None = None
    reset: bool = False


class OrderPrepareRequest(_Model):
    intent: ShoppingIntent
    anon_id: AnonId | None = None
    temp_profile: Profile | None = None
    offer_id: str = Field(min_length=1, max_length=80)
    size: str | None = Field(default=None, max_length=8)


class PreparedOrder(_Model):
    offer_id: str
    title: str
    shop_name: str
    color_label: str
    size: str | None
    price_vnd: int = Field(ge=0)
    shipping_fee_vnd: int | None
    verified_discount_vnd: int = Field(ge=0)
    momo_voucher_vnd: int = Field(ge=0)
    total_vnd: int | None
    eta_from: dt.date | None
    eta_to: dt.date | None
    return_days: int | None
    open_url: str


class OrderPrepareResponse(_Model):
    simulated: Literal[True] = True
    recheck_status: Literal["unchanged", "changed", "no_longer_fits", "unavailable"]
    order: PreparedOrder
    checks: list[CheckResult]
    can_pay: bool
    note: str
