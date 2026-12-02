"""Ca bắt buộc dựng trực tiếp, không qua fixture catalog."""

import datetime as dt

from saleai.core import size, stock, total
from saleai.schemas.shop import Measurements, Offer, SizeChart


def make_offer(**changes) -> Offer:
    data = {
        "offer_id": "x-1", "product_id": "x", "shop_id": "shop", "shop_name": "Shop (HƯ CẤU)",
        "title": "Áo", "url": "https://example.com/saleai-demo/x", "color": "trang", "color_label": "Trắng",
        "category": "ao_so_mi", "price_vnd": 459000, "shipping_fee_vnd": 55000,
        "checked_at": dt.datetime(2026, 12, 4, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=7))),
    }
    return Offer(**{**data, **changes})


def test_mau_a_over_budget():
    offer = make_offer()
    assert total.compute(offer) == 514000
    check = total.check_budget(offer, 500000)
    assert (check.status, check.reason) == ("fail", "over_budget")


def test_mau_b_size_xl_then_out_of_stock():
    chart = SizeChart(measure_type="garment", rows=[
        {"size": "L", "chest_cm": 98}, {"size": "XL", "chest_cm": 104},
    ])
    recommended, need, row, check = size.recommend(chart, Measurements(chest_cm=92), "regular")
    assert (recommended, need, row, check.status) == ("XL", 100, 104, "pass")
    offer = make_offer(stock_by_size={"L": 3, "XL": 0}, size_chart=chart)
    result = stock.check(offer, recommended)
    assert (result.status, result.reason) == ("fail", "out_of_stock")


def test_voucher_reduces_total():
    offer = make_offer(price_vnd=419000, shipping_fee_vnd=30000, momo_voucher_vnd=20000)
    assert total.compute(offer) == 429000
    assert total.check_budget(offer, 429000).status == "pass"
