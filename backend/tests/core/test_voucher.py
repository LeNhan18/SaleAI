from datetime import date

import pytest
from pydantic import ValidationError

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.core import recheck, total
from saleai.schemas.shop import Offer


def test_voucher_total_message_boundaries_and_missing_shipping():
    offer = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    assert total.compute_before_voucher(offer) == 429000
    assert total.compute(offer) == 409000
    check = total.check_budget(offer, 500000)
    assert check.message == "399.000đ + ship 30.000đ − voucher MoMo 20.000đ = 409.000đ, trong ngân sách 500.000đ"
    assert total.check_budget(offer, 409000).status == "pass"
    assert total.check_budget(offer, 408999).status == "fail"
    larger_than_price = Offer.model_validate({**offer.model_dump(), "momo_voucher_vnd": 420000})
    assert total.compute(larger_than_price) == 9000
    assert total.compute(offer.model_copy(update={"momo_voucher_vnd": 999999})) == 0
    assert total.compute(offer.model_copy(update={"shipping_fee_vnd": None})) is None
    for value in [-1, 430000]:
        with pytest.raises(ValidationError):
            Offer.model_validate({**offer.model_dump(), "momo_voucher_vnd": value})
    discounted = offer.model_copy(update={"verified_discount_vnd": 10000})
    assert total.compute(discounted) == 399000
    assert "giảm giá 10.000đ" in total.check_budget(discounted, 500000).message


def test_voucher_changes_rechecked():
    from tests.core.test_summary import verified

    before = verified()
    after = before.model_copy(update={"offer": before.offer.model_copy(update={"momo_voucher_vnd": 0})})
    assert recheck.compare(before, after, "L")[0].field == "momo_voucher_vnd"


@pytest.mark.parametrize("discount,voucher,effective_offer,effective_voucher", [
    (424000, 20000, 424000, 5000),
    (500000, 20000, 429000, 0),
    (500000, 0, 429000, 0),
])
def test_deductions_are_capped_at_the_remaining_price(discount, voucher, effective_offer, effective_voucher):
    original = MockMarketplaceAdapter().get_offer("gio-oxford-xanhnhat", date(2026, 12, 4))
    offer = Offer.model_validate({
        **original.model_dump(), "verified_discount_vnd": discount, "momo_voucher_vnd": voucher,
    })
    price = total.breakdown(offer)
    assert price.verified_discount_vnd == effective_offer and price.momo_voucher_vnd == effective_voucher
    assert price.gross_vnd - price.verified_discount_vnd - price.momo_voucher_vnd == price.total_vnd == 0
    check = total.check_budget(offer, 0)
    assert check.numbers["total_vnd"] == 0 and check.status == "pass"
    assert f"giảm giá {total.format_vnd(effective_offer)}" in check.message
    if voucher:
        assert f"voucher MoMo {total.format_vnd(effective_voucher)}" in check.message
    assert "ưu đãi áp dụng tối đa" in check.message
