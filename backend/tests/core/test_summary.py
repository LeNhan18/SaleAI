from datetime import date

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
