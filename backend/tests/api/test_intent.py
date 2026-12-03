import json
from dataclasses import replace
from threading import BoundedSemaphore

import pytest

from saleai.ai.errors import AIRequestFailed, AIUnavailable
from saleai.config import settings
from saleai.schemas.shop import IntentRequest, Profile
from saleai.services import intent
from tests.core.test_rank import fixture


def test_asr_spelling_is_normalized_in_the_existing_single_intent_call(monkeypatch):
    requests = []

    def reply(system, user, **kwargs):
        requests.append(json.loads(user))
        assert system.startswith("v9\n")
        return {"mode": "new", "intent": {"category": "ao_so_mi", "budget_max_vnd": 459000}}

    monkeypatch.setattr(intent.llm_client, "chat_json", reply)
    result = intent.parse(
        IntentRequest(text="  không lấy áo xơ mi size XL trên 459.000đ  "),
        None, replace(settings, ai_mode="live"),
    )
    assert len(requests) == 1
    assert requests[0]["text"] == "không lấy áo sơ mi size XL trên 459.000đ"
    assert result.intent.budget_max_vnd == 459000


def test_duplicate_unset_model_output_retries_without_losing_budget(monkeypatch):
    calls = []

    def reply(system, user, **kwargs):
        calls.append(True)
        if len(calls) == 1:
            return {"mode": "delta", "delta": {
                "set": {"color": "xanh_nhat"}, "unset": ["budget_max_vnd", "budget_max_vnd"],
            }}
        return {"mode": "delta", "delta": {"set": {"color": "xanh_nhat"}, "unset": ["deadline"]}}

    monkeypatch.setattr(intent.llm_client, "chat_json", reply)
    current = fixture("intent_new")["intent"]
    result = intent.parse(
        IntentRequest(text="bỏ hạn giao đổi sang xanh nhạt", current=current),
        None, replace(settings, ai_mode="live"),
    )
    assert len(calls) == 2 and set(result.changed_fields) == {"color", "deadline"}
    assert result.intent.budget_max_vnd == current["budget_max_vnd"]


@pytest.mark.parametrize("current", [None, {"category": "ao_so_mi", "color": "trang"}])
def test_retry_for_conflicting_delta_restricts_unset_without_applying_invalid_output(monkeypatch, current):
    attempts = []

    def reply(system, user, **kwargs):
        allowed = list(kwargs["json_schema"]["$defs"]["IntentDelta"]["properties"]["unset"]["items"]["enum"])
        attempts.append(allowed)
        if len(attempts) == 1:
            return {"mode": "delta", "delta": {
                "set": {"color": "xanh_nhat", "budget_max_vnd": 700000}, "unset": ["color"],
            }}
        assert "color" not in allowed and "budget_max_vnd" not in allowed
        assert "deadline" in allowed
        return {"mode": "delta", "delta": {"set": {"color": "xanh_nhat", "budget_max_vnd": 700000}}}

    monkeypatch.setattr(intent.llm_client, "chat_json", reply)
    output = intent.parse(
        IntentRequest(text="Đổi sang xanh nhạt dưới 700 nghìn", current=current),
        None, replace(settings, ai_mode="live"),
    )
    assert len(attempts) == 2 and "color" in attempts[0]
    assert output.intent.color == "xanh_nhat" and output.intent.budget_max_vnd == 700000


def test_busy_model_returns_safe_error_without_a_second_attempt(client, monkeypatch):
    slot = BoundedSemaphore(1)
    assert slot.acquire(blocking=False)
    monkeypatch.setattr(intent.llm_client, "_requests", slot)
    original = intent.llm_client.chat_json
    calls = []

    def tracked(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(intent.llm_client, "chat_json", tracked)
    client.app.state.settings = replace(client.app.state.settings, ai_mode="live")
    try:
        response = client.post("/shop/intent", json={"text": "yêu cầu giả lập"})
        assert response.status_code == 502
        assert "nhiều yêu cầu" in response.json()["detail"]
        assert calls == [True]
    finally:
        slot.release()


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


def test_transport_failure_returns_once_and_current_conditions_still_searchable(client, monkeypatch):
    calls = []

    def offline(*args, **kwargs):
        calls.append(kwargs["timeout"])
        raise AIRequestFailed("AI phản hồi chậm; vui lòng thử lại.")

    client.app.state.settings = replace(settings, ai_mode="live")
    monkeypatch.setattr(intent.llm_client, "chat_json", offline)
    current = fixture("intent_new")["intent"]
    result = client.post("/shop/intent", json={"text": "Tăng ngân sách lên 600 nghìn.", "current": current})
    assert result.status_code == 502 and result.json()["detail"] == "AI phản hồi chậm; vui lòng thử lại."
    assert len(calls) == 1 and 0 < calls[0] <= 30
    search = client.post("/shop/search", json={"intent": current})
    assert search.status_code == 200 and search.json()["intent"] == current


def test_retry_for_invalid_model_output_uses_remaining_intent_timeout(monkeypatch):
    times = iter([100.0, 100.0, 126.0])
    monkeypatch.setattr(intent, "monotonic", lambda: next(times))
    timeouts = []

    def respond(*args, **kwargs):
        timeouts.append(kwargs["timeout"])
        if len(timeouts) == 1:
            raise AIUnavailable("JSON chưa hợp lệ.")
        return {"mode": "new", "intent": {"category": "ao_so_mi"}}

    monkeypatch.setattr(intent.llm_client, "chat_json", respond)
    result = intent.parse(IntentRequest(text="Test"), None, replace(settings, ai_mode="live"))
    assert result.intent.category == "ao_so_mi" and timeouts == [30, 4]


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


@pytest.mark.parametrize("request_text,color,wanted", [
    ("Tìm áo sơ mi trắng đi làm, dưới 450 nghìn cả ship.", "trang", ["budget_max_vnd"]),
    ("Tìm giúp tôi áo sơ mi màu xanh da trời cho em.", "xanh_nhat", ["budget_max_vnd"]),
    ("Mua sơ mi đi làm.", "trang", ["color", "budget_max_vnd"]),
    ("Mua sơ mi đen đi làm.", "trang", ["color", "budget_max_vnd"]),
    ("Tìm áo phỏng vấn, nhận trước thứ Hai.", "trang", ["category", "color", "budget_max_vnd"]),
    ("Tìm sơ mi trắng hoặc sơ mi đen.", "trang", ["category", "color", "budget_max_vnd"]),
    ("Tìm sơ mi trắng hoặc đen.", "trang", ["color", "budget_max_vnd"]),
    ("Tìm sơ mi trắng/đen đều được.", "trang", ["color", "budget_max_vnd"]),
    ("Tìm áo sơ mi trắng/quần tây đều được.", "trang", ["category", "color", "budget_max_vnd"]),
    ("Tìm sơ mi/áo thun đều được.", "trang", ["category", "color", "budget_max_vnd"]),
    ("Tìm sơ mi trắng nhưng tôi không lấy màu trắng.", "trang", ["color", "budget_max_vnd"]),
    ("Mua áo sơ mi đến trước thứ Hai.", "den", ["color", "budget_max_vnd"]),
    ("Mua ao so mi den truoc thu Hai.", "den", ["color", "budget_max_vnd"]),
    ("Tìm áo sơ mi bé trai.", "be", ["color", "budget_max_vnd"]),
    ("Tim ao so mi trang tri hoa.", "trang", ["color", "budget_max_vnd"]),
    ("Tôi muốn tìm áo sơ mi màu trắng.", "trang", ["budget_max_vnd"]),
    ("Tìm sơ mi trắng đến trước thứ Hai.", "trang", ["budget_max_vnd"]),
])
def test_explicit_product_labels_only_when_value_is_stated(monkeypatch, request_text, color, wanted):
    reply = {"mode": "new", "intent": {
        "category": "ao_so_mi", "color": color, "budget_max_vnd": 450000,
        "inferred_fields": ["category", "color", "budget_max_vnd"],
    }}
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: reply)
    output = intent.parse(IntentRequest(text=request_text), None, replace(settings, ai_mode="live"))
    assert output.intent.inferred_fields == wanted
    assert output.intent.budget_max_vnd == 450000 and output.intent.color == color


@pytest.mark.parametrize("request_text", ["Vậy giúp mình chọn đồ đi tiệc nhé.", "Vay giup minh chon do di tiec nhe"])
def test_discourse_marker_does_not_confirm_category(monkeypatch, request_text):
    reply = {"mode": "new", "intent": {"category": "vay", "inferred_fields": ["category"]}}
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: reply)
    output = intent.parse(
        IntentRequest(text=request_text), None, replace(settings, ai_mode="live"),
    )
    assert output.intent.inferred_fields == ["category"]


@pytest.mark.parametrize("request_text,fields,wanted", [
    ("Chỉ hạ ngân sách xuống 450 nghìn.", {"budget_max_vnd": 450000}, ["category", "color"]),
    ("Chốt màu trắng nhé.", {}, ["category"]),
    ("Giữ màu trắng, hạ trần còn 450 nghìn.", {"budget_max_vnd": 450000}, ["category"]),
    ("Chốt sơ mi.", {}, ["color"]),
    ("Sơ mi hay áo thun đều được.", {}, ["category", "color"]),
    ("Trắng/đen đều được.", {}, ["category", "color"]),
])
def test_delta_drops_inference_label_only_for_confirmed_equal_value(monkeypatch, request_text, fields, wanted):
    reply = {"mode": "delta", "delta": {"set": {"category": "ao_so_mi", "color": "trang", **fields}}}
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: reply)
    current = fixture("intent_new")["intent"]
    output = intent.parse(
        IntentRequest(text=request_text, current=current), None, replace(settings, ai_mode="live"),
    )
    assert output.mode == "delta" and output.intent.inferred_fields == wanted
    assert output.changed_fields == list(fields)
    assert output.intent.budget_max_vnd == fields.get("budget_max_vnd", 500000)


def test_simple_confirmation_preserves_values_and_works_in_mock(client):
    current = fixture("intent_new")["intent"]
    result = client.post("/shop/intent", json={"text": "Chốt màu trắng nhé.", "current": current}).json()
    assert result["mode"] == "delta" and result["changed_fields"] == []
    assert result["intent"] == {**current, "inferred_fields": ["category"]}
    result = client.post("/shop/intent", json={"text": "Chốt màu đen.", "current": current}).json()
    assert result["mode"] == "delta" and result["changed_fields"] == ["color"]
    assert result["intent"] == {**current, "color": "den", "inferred_fields": ["category"]}


@pytest.mark.parametrize("request_text", [
    "Giữ màu trắng, hạ trần còn 450 nghìn.", "Lấy sơ mi, à thôi lấy áo thun.", "Chọn sơ mi?",
])
def test_unknown_mock_followup_returns_safe_error_instead_of_resetting_current(client, request_text):
    current = fixture("intent_new")["intent"]
    response = client.post("/shop/intent", json={"text": request_text, "current": current})
    assert response.status_code == 502
    assert response.json()["detail"].startswith("Chưa hiểu phần bạn muốn đổi.")


def test_confirmation_is_not_lost_when_model_omits_repeated_value(monkeypatch):
    reply = {"mode": "delta", "delta": {"set": {"budget_max_vnd": 450000}}}
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: reply)
    current = fixture("intent_new")["intent"]
    output = intent.parse(
        IntentRequest(text="Giữ màu trắng, hạ trần còn 450 nghìn.", current=current),
        None, replace(settings, ai_mode="live"),
    )
    assert output.intent.inferred_fields == ["category"]
    assert output.intent.color == "trang" and output.changed_fields == ["budget_max_vnd"]


def test_direct_choice_bypasses_model_and_multi_clause_uses_model(monkeypatch):
    calls = []

    def reply(*args, **kwargs):
        calls.append(True)
        return {"mode": "delta", "delta": {"set": {"color": "xanh_nhat", "budget_max_vnd": 450000}}}

    monkeypatch.setattr(intent.llm_client, "chat_json", reply)
    current = fixture("intent_new")["intent"]
    live = replace(settings, ai_mode="live")
    same = intent.parse(IntentRequest(text="Chốt màu trắng.", current=current), None, live)
    assert not calls and same.intent.inferred_fields == ["category"]
    new = intent.parse(IntentRequest(text="Chốt sơ mi xanh nhạt.", current=current), None, live)
    assert not calls and new.intent.color == "xanh_nhat" and new.changed_fields == ["color"]
    combined = intent.parse(
        IntentRequest(text="Chốt sơ mi xanh nhạt, hạ trần còn 450 nghìn.", current=current), None, live,
    )
    assert calls and combined.changed_fields == ["color", "budget_max_vnd"]


@pytest.mark.parametrize("request_text,delta,field,value", [
    ("Lấy sơ mi, à thôi lấy áo thun.", {"set": {"category": "ao_thun"}}, "category", "ao_thun"),
    ("Giữ màu trắng, à thôi bỏ yêu cầu màu.", {"unset": ["color"]}, "color", None),
    ("Giữ màu trắng, nhưng đổi ý lấy đen.", {"set": {"color": "den"}}, "color", "den"),
])
def test_mixed_utterance_does_not_override_replacement_or_removal(monkeypatch, request_text, delta, field, value):
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: {"mode": "delta", "delta": delta})
    current = fixture("intent_new")["intent"]
    output = intent.parse(IntentRequest(text=request_text, current=current), None, replace(settings, ai_mode="live"))
    assert output.changed_fields == [field]
    assert getattr(output.intent, field) == value


def test_question_is_not_treated_as_confirmation(monkeypatch):
    reply = {"mode": "delta", "delta": {"set": {"category": "ao_so_mi"}}}
    monkeypatch.setattr(intent.llm_client, "chat_json", lambda *a, **k: reply)
    current = fixture("intent_new")["intent"]
    output = intent.parse(
        IntentRequest(text="Chọn sơ mi?", current=current), None, replace(settings, ai_mode="live"),
    )
    assert output.intent.inferred_fields == current["inferred_fields"]
