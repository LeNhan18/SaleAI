from dataclasses import replace

from saleai.services import semantic, summary
from tests.api.test_shop import comparable, setup_search


def test_semantic_api_preserves_filters_and_falls_back(client, monkeypatch):
    request, baseline = setup_search(client)
    service = client.app.state.shop
    service.config = replace(service.config, ai_mode="live", semantic_matching=True)
    monkeypatch.setattr(summary, "generate", lambda result, config: result.summary)
    monkeypatch.setattr(semantic.embeddings, "encode", lambda texts: [[1, 0] for _ in texts])
    enriched = client.post("/shop/search", json=request).json()
    assert len(enriched["results"]) == len(baseline["results"])
    for actual, previous in zip(enriched["results"], baseline["results"], strict=True):
        assert actual["reasons"] == previous["reasons"] + ["Khớp phong cách công sở"]
        assert comparable({k: v for k, v in actual.items() if k != "reasons"}) == comparable(
            {k: v for k, v in previous.items() if k != "reasons"}
        )

    def unavailable(texts):
        raise RuntimeError("no model")

    monkeypatch.setattr(semantic.embeddings, "encode", unavailable)
    assert comparable(client.post("/shop/search", json=request).json()) == comparable(baseline)
