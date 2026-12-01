from datetime import date

import pytest

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import rank, recheck
from saleai.core.summary import acceptable, facts
from saleai.schemas.shop import FieldChange, Profile, ShoppingIntent
from tests.core.test_rank import fixture


def verified():
    return rank.evaluate(
        MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4)),
        ShoppingIntent.model_validate(fixture("search_lightblue")["intent"]),
        Profile.model_validate(fixture("profile")),
    )


def test_summary_provenance_for_numbers_sizes_dates_and_risks():
    result = verified()
    data, numbers, sizes = facts(result)
    assert "title" not in data and "shop_name" not in data
    assert acceptable("409.000đ cả ship, size L, giao Chủ nhật.", result, numbers, sizes)
    assert not acceptable("Giao ngày 9", result, numbers, sizes)
    assert not acceptable("Giao ngày 12", result, numbers, sizes)
    assert not acceptable("Giao 2026-12-12", result, numbers, sizes)
    assert not acceptable("Giao 05/06/2026.", result, numbers, sizes)
    assert not acceptable("Giao 12/05.", result, numbers, sizes)
    assert not acceptable("Giao 05-06-2026.", result, numbers, sizes)
    assert not acceptable("Giao ngày 5 tháng 6.", result, numbers, sizes)
    assert not acceptable("Chỉ 12đ", result, numbers, sizes)
    assert not acceptable("Chỉ 12 đồng", result, numbers, sizes)
    assert not acceptable("Giao Thứ Ba", result, numbers, sizes)
    assert not acceptable("Giá 399.000đ", result, numbers, sizes)
    assert not acceptable("cỡ XL", result, numbers, sizes)
    assert not acceptable("XL rất đẹp", result, numbers, sizes)
    assert not acceptable("Cam kết vừa", result, numbers, sizes)
    result.all_pass = False
    assert not acceptable("409.000đ cả ship", result, numbers, sizes)


def test_price_change_reason():
    result = recheck.describe_changes(verified(), [FieldChange(field="price_vnd", before=399000, after=419000)])
    assert result.reasons == ["Đủ mọi điều kiện", "Giá vừa tăng 20.000đ"]


@pytest.mark.parametrize("claim", [
    "Tổng một triệu đồng cả ship, size L.",
    "409 nghìn cả ship, size L, giao trong 409 ngày.",
    "409.000đ cả ship, size L, ngực áo 409 cm.",
    "Còn 5 sản phẩm size L.",  # 5 is an ETA day, not a confirmed stock count.
    "Dự kiến giao trong hai hôm.",
    "Chỉ 5₫, size L.",  # 5 is an allowed number for a different claim.
    "Size L, tổng -409.000đ cả ship.",
    "Size L, tổng âm 409.000 đồng cả ship.",
    "Size L, tổng 409 nghìn tỷ đồng.",
    "Giao ２０２６-０６-１２.",
])
def test_all_pass_summary_requires_grounded_quantities(claim):
    result = verified()
    _, numbers, sizes = facts(result)
    assert not acceptable(claim, result, numbers, sizes)


def test_grounded_total_and_calendar_day_in_natural_vietnamese():
    result = verified()
    _, numbers, sizes = facts(result)
    assert acceptable("Tổng 409.000 ₫ cả ship, size L, dự kiến giao thứ Bảy ngày 5.", result, numbers, sizes)
    assert acceptable("Tổng 409 nghìn đồng cả ship, size L.", result, numbers, sizes)


@pytest.mark.parametrize("size", ["2XL", "42"])
def test_number_in_size_is_allowed_only_as_size(size):
    result = verified()
    result.recommended_size = size
    _, numbers, sizes = facts(result)
    assert acceptable(f"Chọn size {size} theo bảng shop.", result, numbers, sizes)
    assert not acceptable(f"Còn {size.removesuffix('XL')} sản phẩm.", result, numbers, sizes)
