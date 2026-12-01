from dataclasses import replace

import pytest

from saleai.ai.errors import AIUnavailable
from saleai.config import settings
from saleai.schemas.shop import IntentRequest, Profile
from saleai.services import intent
from tests.core.test_rank import fixture


def test_demo_new_delta_exact(client):
    first = client.post("/shop/intent", json={"text": intent.DEMO_TEXT}).json()
    assert first == fixture("intent_new")
    second = client.post(
        "/shop/intent",
        json={
            "text": "Đổi sang xanh nhạt, giữ mọi thứ khác.",
            "current": first["intent"],
        },
    ).json()
    assert second == fixture("intent_delta")


def test_unknown_temp_save_and_default_budget(client):
    profile = fixture("profile")
    assert client.put("/shop/profile", json=profile).is_success
    current = fixture("intent_new")["intent"]
    current["budget_max_vnd"] = None
    for text, field, value in [
        ("lần này mua cho em tôi", "profile_mode", "temp"),
        ("lưu số đo này", "save_profile", True),
    ]:
        body = {"text": text, "current": current, "anon_id": profile["anon_id"]}
        result = client.post("/shop/intent", json=body).json()
        assert result["intent"][field] == value
        if value == "temp":
            assert result["intent"]["budget_max_vnd"] is None
        else:
            assert result["intent"]["budget_max_vnd"] == 500000
            assert "budget_max_vnd" in result["changed_fields"]
    unknown = client.post("/shop/intent", json={"text": "tôi cần mua gì đó"}).json()
    assert unknown["needs_clarification"] == ["category"]
    assert (
        client.get("/shop/profile", params={"anon_id": profile["anon_id"]}).json()["measurements"]
        == profile["measurements"]
    )


def test_live_schema_retry_and_safe_error_with_stub(monkeypatch):
    calls = []

    def fake(system, user, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return {"mode": "new", "intent": {"deliver_by": "2026-12-06"}}
        return {"mode": "new", "intent": {"category": "ao_so_mi", "deadline": {"kind": "weekday", "weekday": 0}}}

    monkeypatch.setattr(intent.llm_client, "chat_json", fake)
    result = intent.parse(
        IntentRequest(text="test"),
        Profile(anon_id="8f6c1b52-3c1e-4e0a-9d3e-bbbbbbbbbbbb", default_budget_vnd=300000),
        replace(settings, ai_mode="live"),
    )
    assert len(calls) == 2 and result.intent.deliver_by.isoformat() == "2026-12-06"
    assert result.intent.budget_max_vnd == 300000
    assert "deliver_by" not in str(calls[0]["json_schema"])
    monkeypatch.setattr(
        intent.llm_client, "chat_json", lambda *a, **k: {"mode": "delta", "delta": {"set": {"color": "bad"}}}
    )
    with pytest.raises(AIUnavailable, match="Chưa hiểu"):
        intent.parse(IntentRequest(text="test", current=result.intent), None, replace(settings, ai_mode="live"))


def test_live_delta_without_current_becomes_new_intent(monkeypatch):
    live = replace(settings, ai_mode="live")
    reply = {"mode": "delta", "delta": {"set": {"category": "ao_so_mi", "color": "trang",
                                                 "deadline": {"kind": "weekday", "weekday": 0}}}}
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: reply)
    result = intent.parse(IntentRequest(text="áo sơ mi trắng"), None, live)
    assert result.intent.category == "ao_so_mi" and result.intent.color == "trang"
    assert result.intent.deliver_by.isoformat() == "2026-12-06"
    # Có current thì vẫn áp delta như cũ, giữ nguyên trường khác.
    result = intent.parse(IntentRequest(text="đổi màu", current=result.intent),
                          None, replace(live))
    assert result.mode == "delta" and result.intent.color == "trang"
    monkeypatch.setattr(intent.llm_client, "chat_json",
                        lambda *a, **k: {"mode": "delta", "delta": {"set": {"color": "xanh_nhat"}}})
    assert intent.parse(IntentRequest(text="xanh nhạt", current=result.intent), None, live).intent.color == "xanh_nhat"
    # set không hợp lệ khi không có current → lỗi an toàn sau 2 lần thử.
    monkeypatch.setattr(intent.llm_client, "chat_json",
                        lambda *a, **k: {"mode": "delta", "delta": {"set": {"color": "bad"}}})
    with pytest.raises(AIUnavailable, match="Chưa hiểu"):
        intent.parse(IntentRequest(text="x"), None, live)
