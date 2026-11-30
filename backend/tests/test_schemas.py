"""Schema phải nhận đúng ví dụ trong docs/api-contract.md và từ chối trường lạ."""

import pytest
from pydantic import ValidationError

from saleai.ai.judge import check
from saleai.schemas.shop import DeadlineSpec, IntentDelta, ShoppingIntent


def test_intent_example_from_contract() -> None:
    intent = ShoppingIntent.model_validate({
        "category": "ao_so_mi", "occasion": "phong_van", "color": "trang", "budget_max_vnd": 500000,
        "deadline": {"kind": "weekday", "weekday": 0, "inclusive": False},
        "inferred_fields": ["category", "color"],
    })
    assert intent.deliver_by is None
    assert intent.profile_mode == "self"


def test_intent_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        ShoppingIntent.model_validate({"price": 1})


def test_delta_only_known_fields() -> None:
    assert IntentDelta.model_validate({"set": {"color": "xanh_nhat"}}).set == {"color": "xanh_nhat"}
    with pytest.raises(ValidationError):
        IntentDelta.model_validate({"set": {"deliver_by": "2026-12-06"}})


def test_deadline_weekday_range() -> None:
    with pytest.raises(ValidationError):
        DeadlineSpec(kind="weekday", weekday=7)


def test_judge_accepts_thousands_shorthand_and_flags_stray() -> None:
    assert check("Mẫu này 429 nghìn cả ship, size L", {429000}, {"L"}) == []
    assert check("Mẫu này 399 nghìn", {429000})
    assert check("Mẫu này size XL", {429000}, {"L"})
