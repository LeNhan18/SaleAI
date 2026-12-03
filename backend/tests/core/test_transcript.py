import re
import unicodedata

import pytest

from saleai.core.transcript import normalize_transcript


def test_duplicate_unset_is_rejected_before_any_intent_change():
    from saleai.core.delta import apply
    from saleai.schemas.shop import IntentDelta, ShoppingIntent

    original = ShoppingIntent(category="ao_so_mi", color="trang", budget_max_vnd=500000)
    before = original.model_dump()
    with pytest.raises(ValueError, match="một lần"):
        apply(original, IntentDelta(set={"color": "xanh_nhat"}, unset=["budget_max_vnd", "budget_max_vnd"]))
    assert original.model_dump() == before


@pytest.mark.parametrize("original,expected", [
    ("  áo\t xơ mi  ", "áo sơ mi"),
    ("Áo xơmi trắng", "Áo sơ mi trắng"),
    ("ÁO SƠ MY", "ÁO SƠ MI"),
    ("áo sơmi", "áo sơ mi"),
    ("áo thung đen dưới 500k cả sip", "áo thun đen dưới 500k cả ship"),
    ("áo xơ mi cả xíp", "áo sơ mi cả ship"),
    ("xơ mi là tên cửa hàng", "xơ mi là tên cửa hàng"),
    ("tui không muốn túi sách", "tui không muốn túi sách"),
    ("size em hay size M?", "size em hay size M?"),
    ("không quá một triệu hai", "không quá một triệu hai"),
    ("", ""),
])
def test_only_unambiguous_domain_spellings_are_changed(original, expected):
    assert normalize_transcript(original) == expected


def test_normalization_is_idempotent_and_keeps_unicode_and_punctuation():
    value = unicodedata.normalize("NFD", "Không lấy áo xơ mi, chọn size XL/L? Giá 459.000đ!")
    result = normalize_transcript(value)
    assert result == "Không lấy áo sơ mi, chọn size XL/L? Giá 459.000đ!"
    assert normalize_transcript(result) == result


@pytest.mark.parametrize("value", [
    "không lấy áo xơ mi size XL; dưới 459.000 + ship 55.000, trước thứ Hai 06/12/2026",
    "đừng lấy áo sơ my size M/L, ngực 92.5cm, vai 44, không quá một triệu hai",
    "tránh áo thung đen hay trắng; 0đ, 1.200.000đ hoặc 700k, chưa cần giao",
])
def test_numbers_sizes_negation_and_choices_are_preserved(value):
    result = normalize_transcript(value)
    assert re.findall(r"\d+(?:[.,/]\d+)*", result) == re.findall(r"\d+(?:[.,/]\d+)*", value)
    assert re.findall(r"\b(?:XS|S|M|L|XL|XXL)\b", result) == re.findall(r"\b(?:XS|S|M|L|XL|XXL)\b", value)
    protected = r"không|đừng|tránh|chưa|hay|hoặc|trước|sau|dưới|quá"
    assert re.findall(protected, result) == re.findall(protected, value)
