from dataclasses import replace

from saleai.config import settings
from saleai.services import summary
from tests.core.test_summary import verified


def test_mock_never_calls_llm_and_live_judges_with_fallback(monkeypatch):
    result = verified()

    def forbidden(*args, **kwargs):
        raise AssertionError("Must not call LLM in mock")

    monkeypatch.setattr(summary.llm_client, "chat_json", forbidden)
    assert summary.generate(result, settings) == result.summary
    calls = []

    def fake(system, user, **kwargs):
        calls.append(user)
        return {"text": "409.000đ cả ship, size L."}

    monkeypatch.setattr(summary.llm_client, "chat_json", fake)
    live = replace(settings, ai_mode="live")
    assert summary.generate(result, live) == "409.000đ cả ship, size L."
    assert result.offer.title not in calls[0] and result.offer.shop_name not in calls[0]
    monkeypatch.setattr(summary.llm_client, "chat_json", lambda *a, **k: {"text": "Giao ngày 9"})
    assert summary.generate(result, live) == result.summary
    monkeypatch.setattr(summary.llm_client, "chat_json", lambda *a, **k: {"text": "Tổng một triệu đồng."})
    assert summary.generate(result, live) == result.summary
    monkeypatch.setattr(summary.llm_client, "chat_json", lambda *a, **k: {"text": "Voucher 409.000đ, size L."})
    assert summary.generate(result, live) == result.summary
    monkeypatch.setattr(summary.llm_client, "chat_json", lambda *a, **k: {"extra": "bad"})
    assert summary.generate(result, live) == result.summary


def test_only_all_pass_results_call_llm(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from saleai.main import create_app
    from saleai.schemas.shop import SearchRequest

    calls = []

    def fake(system, user, **kwargs):
        calls.append(user)
        return {"text": "409.000đ cả ship, size L."}

    monkeypatch.setattr(summary.llm_client, "chat_json", fake)
    monkeypatch.setattr("saleai.services.shop.semantic.enrich", lambda results, intent, config: results)
    with TestClient(create_app(replace(settings, db_path=tmp_path / "p.sqlite3"))) as client:
        shop = client.app.state.shop
        shop.config = replace(settings, ai_mode="live")
        request = SearchRequest.model_validate({
            "intent": {"category": "ao_so_mi", "color": "xanh_nhat", "budget_max_vnd": 500000},
            "anon_id": None,
        })
        response = shop.search(request)
    everything = response.results + response.rejected
    assert response.rejected and len(everything) > len([r for r in everything if r.all_pass])
    assert len(calls) == len([r for r in everything if r.all_pass])
