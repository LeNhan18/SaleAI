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
    monkeypatch.setattr(summary.llm_client, "chat_json", lambda *a, **k: {"extra": "bad"})
    assert summary.generate(result, live) == result.summary
