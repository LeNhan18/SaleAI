from io import BytesIO
from types import SimpleNamespace

import pytest

from saleai.adapters import woocommerce


def test_deep_json_from_one_shop_is_reported_unavailable(monkeypatch):
    raw = b"[" * 20000 + b"]" * 20000
    monkeypatch.setattr(
        woocommerce, "build_opener", lambda *args: SimpleNamespace(open=lambda *args, **kwargs: BytesIO(raw)),
    )
    with pytest.raises(woocommerce.CatalogUnavailable):
        woocommerce.read_json(woocommerce.SHOPS[0], "?per_page=12")
