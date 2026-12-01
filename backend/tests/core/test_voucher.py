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
