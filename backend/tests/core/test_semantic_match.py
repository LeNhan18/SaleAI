from dataclasses import replace
from math import nan

import pytest

from saleai.config import settings
from saleai.core.match import cosine, exact_keyword, semantic_reasons
from saleai.schemas.shop import ShoppingIntent
from saleai.services import semantic
from tests.core.test_summary import verified


def test_cosine_threshold_invalid_vectors_and_exact_match():
    assert cosine([1, 0], [1, 0]) == 1
    assert cosine([1, 0], [0, 1]) == 0
    assert cosine([1, 0], [-1, 0]) == -1
    assert cosine([0, 0], [1, 0]) is None
    assert cosine([1], [1, 0]) is None
    assert cosine([nan], [1]) is None
    assert cosine([], []) is None
    assert exact_keyword("cotton", "COTTON Oxford")
    assert not exact_keyword(" ", "cotton")
    text = "Business casual"
    assert semantic_reasons(["công sở"], text, {"công sở": [1, 0], text: [0.6, 0.8]}) == ["Khớp phong cách công sở"]
    assert semantic_reasons(["công sở"], text, {"công sở": [1, 0], text: [0.59, 0.81]}) == []
    assert semantic_reasons(["casual"], text, {"casual": [1, 0], text: [1, 0]}) == []


def test_semantic_adds_only_reason_and_preserves_every_hard_result():
    result = verified()
    intent = ShoppingIntent(keywords=["công sở"])
    config = replace(settings, ai_mode="live", semantic_matching=True)
    output = semantic.enrich([result], intent, config, encoder=lambda texts: [[1, 0] for _ in texts])[0]
    assert output.reasons == result.reasons + ["Khớp phong cách công sở"]
    assert output.model_dump(exclude={"reasons"}) == result.model_dump(exclude={"reasons"})
    assert result.reasons != output.reasons


@pytest.mark.parametrize("failure", [None, [], [[0, 0]], [[nan, 0], [1, 0]]])
def test_semantic_failure_returns_original(failure):
    result = verified()
    config = replace(settings, ai_mode="live", semantic_matching=True)
    assert semantic.enrich([result], ShoppingIntent(keywords=["công sở"]), config, encoder=lambda texts: failure) == [
        result
    ]


def test_encoder_exception_and_mock_never_calls_model():
    result = verified()

    def unavailable(texts):
        raise RuntimeError("no model")

    intent = ShoppingIntent(keywords=["công sở"])
    config = replace(settings, ai_mode="live", semantic_matching=True)
    assert semantic.enrich([result], intent, config, encoder=unavailable) == [result]
    assert semantic.enrich([result], intent, replace(config, ai_mode="mock"), encoder=unavailable) == [result]
