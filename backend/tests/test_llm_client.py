import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.client import IncompleteRead
from io import BytesIO
from threading import Barrier, BoundedSemaphore, Event
from urllib.error import HTTPError

import pytest

from saleai.ai import llm_client
from saleai.ai.errors import AIRequestFailed, AIUnavailable
from saleai.config import settings

SCHEMA = {"type": "object", "properties": {"color": {"enum": ["trang"]}}}
SUCCESS = json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": '{"color":"trang"}'}}]}).encode()


@pytest.mark.parametrize("capacity", [1, 2])
def test_busy_llm_is_rejected_before_network_and_slot_is_reused(monkeypatch, capacity):
    entered, release = Barrier(capacity + 1), Event()
    calls = []
    monkeypatch.setattr(llm_client, "_requests", BoundedSemaphore(capacity))

    def slow_post(*args):
        calls.append(True)
        if not release.is_set():
            entered.wait(timeout=3)
        assert release.wait(5)
        return SUCCESS

    monkeypatch.setattr(llm_client, "_post", slow_post)
    with ThreadPoolExecutor(max_workers=capacity) as pool:
        pending = [pool.submit(llm_client.chat_json, "fixed", "synthetic") for _ in range(capacity)]
        try:
            entered.wait(timeout=3)
            with pytest.raises(AIRequestFailed, match="nhiều yêu cầu"):
                llm_client.chat_json("fixed", "synthetic")
            assert len(calls) == capacity
        finally:
            release.set()
        assert all(result.result(timeout=5) == {"color": "trang"} for result in pending)
    assert llm_client.chat_json("fixed", "synthetic") == {"color": "trang"}


def configure(monkeypatch, mode, outcomes, ai_mode="live"):
    monkeypatch.setattr(
        llm_client,
        "settings",
        replace(
            settings,
            ai_mode=ai_mode,
            llm_structured_mode=mode,
            llm_base_url="http://localhost:8999/v1",
        ),
    )
    sent = []

    class Opener:
        def open(self, request, timeout):
            sent.append(json.loads(request.data))
            result = outcomes.pop(0)
            if isinstance(result, Exception):
                raise result
            if isinstance(result, tuple):
                data, headers = result
            else:
                data, headers = result, {}
            stream = BytesIO(data)
            stream.headers = headers
            return stream

    monkeypatch.setattr(llm_client, "build_opener", lambda *a: Opener())
    return sent


@pytest.mark.parametrize("error", [b"invalid-json", HTTPError("http://localhost", 401, "bad", {}, BytesIO())])
def test_llm_slot_is_released_after_failed_call(monkeypatch, error):
    monkeypatch.setattr(llm_client, "_requests", BoundedSemaphore(1))
    configure(monkeypatch, "off", [error, SUCCESS])
    with pytest.raises(AIUnavailable):
        llm_client.chat_json("fixed", "synthetic")
    assert llm_client.chat_json("fixed", "synthetic") == {"color": "trang"}


@pytest.mark.parametrize("mode", ["guided_json", "structured_outputs", "off"])
def test_constraint_payload(monkeypatch, mode):
    sent = configure(monkeypatch, mode, [SUCCESS])
    assert llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA) == {"color": "trang"}
    if mode == "off":
        assert sent[0]["response_format"]["type"] == "json_schema"
    else:
        assert sent[0][mode] == (SCHEMA if mode == "guided_json" else {"json": SCHEMA})
        assert "response_format" not in sent[0]
    assert "extra_body" not in sent[0]


def test_unsupported_falls_back_once_with_sanitized_warning(monkeypatch, caplog):
    error = HTTPError("http://localhost", 400, "bad", {}, BytesIO(b"unknown parameter guided_json SECRET_TRANSCRIPT"))
    sent = configure(monkeypatch, "guided_json", [error, SUCCESS])
    assert llm_client.chat_json("fixed", "private", json_schema=SCHEMA) == {"color": "trang"}
    assert len(sent) == 2 and "guided_json" not in sent[1]
    assert sent[1]["response_format"]["json_schema"]["schema"] == SCHEMA
    assert len(caplog.records) == 1 and "SECRET" not in caplog.text and "private" not in caplog.text


def test_no_fallback_for_auth_or_unrelated_error_and_disabled_mock(monkeypatch):
    for code, detail in [(401, b"unknown guided_json"), (400, b"invalid model")]:
        sent = configure(monkeypatch, "guided_json", [HTTPError("http://localhost", code, "bad", {}, BytesIO(detail))])
        with pytest.raises(AIUnavailable):
            llm_client.chat_json("fixed", "private", json_schema=SCHEMA)
        assert len(sent) == 1
    sent = configure(monkeypatch, "guided_json", [SUCCESS], ai_mode="mock")
    llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA)
    assert "guided_json" not in sent[0]


def test_fallback_failure_is_safe_and_bounded(monkeypatch):
    errors = [
        HTTPError("http://localhost", 422, "bad", {}, BytesIO(b"guided_json unsupported")),
        HTTPError("http://localhost", 500, "SECRET", {}, BytesIO(b"private")),
    ]
    sent = configure(monkeypatch, "guided_json", errors)
    with pytest.raises(AIUnavailable, match="Chưa kết nối"):
        llm_client.chat_json("fixed", "private", json_schema=SCHEMA)
    assert len(sent) == 2


def test_constrained_5xx_falls_back_to_ordinary_request(monkeypatch):
    error = HTTPError("http://localhost", 500, "boom", {}, BytesIO(b"internal error"))
    sent = configure(monkeypatch, "guided_json", [error, SUCCESS])
    assert llm_client.chat_json("fixed", "private", json_schema=SCHEMA) == {"color": "trang"}
    assert len(sent) == 2 and "guided_json" in sent[0] and "guided_json" not in sent[1]
    assert sent[1]["response_format"]["type"] == "json_schema"


def test_5xx_without_constraint_does_not_retry(monkeypatch):
    error = HTTPError("http://localhost", 500, "boom", {}, BytesIO(b"x"))
    sent = configure(monkeypatch, "off", [error])
    with pytest.raises(AIUnavailable):
        llm_client.chat_json("fixed", "private", json_schema=SCHEMA)
    assert len(sent) == 1


@pytest.mark.parametrize("elapsed,expected_timeouts", [(2, [5, 3]), (5, [5])])
def test_structured_output_fallback_shares_timeout(monkeypatch, elapsed, expected_timeouts):
    configure(monkeypatch, "guided_json", [])
    clock = iter([100.0, 100.0 + elapsed, 104.0])
    monkeypatch.setattr(llm_client, "monotonic", lambda: next(clock))
    timeouts = []

    def post(payload, headers, timeout):
        timeouts.append(timeout)
        if len(timeouts) == 1:
            raise HTTPError("http://localhost", 500, "boom", {}, BytesIO())
        return SUCCESS

    monkeypatch.setattr(llm_client, "_post", post)
    if len(expected_timeouts) == 2:
        assert llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA, timeout=5) == {"color": "trang"}
    else:
        with pytest.raises(AIRequestFailed, match="phản hồi chậm"):
            llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA, timeout=5)
    assert timeouts == expected_timeouts


def test_incomplete_http_response_is_transport_error_without_raw_body(monkeypatch):
    sent = configure(monkeypatch, "off", [IncompleteRead(b"synthetic private input", 5)])
    with pytest.raises(AIRequestFailed) as error:
        llm_client.chat_json("fixed", "synthetic")
    assert len(sent) == 1 and "private" not in str(error.value)


@pytest.mark.parametrize("length", ["400", "invalid"])
def test_declared_response_length_is_checked_before_accepting_complete_json(monkeypatch, length):
    sent = configure(monkeypatch, "off", [(SUCCESS, {"Content-Length": length})])
    with pytest.raises(AIRequestFailed, match="Chưa kết nối"):
        llm_client.chat_json("fixed", "synthetic")
    assert len(sent) == 1


def test_deep_json_response_is_invalid_without_uncaught_recursion(monkeypatch):
    configure(monkeypatch, "off", [b"[" * 2000 + b"]" * 2000])
    with pytest.raises(AIUnavailable, match="không|chưa trả"):
        llm_client.chat_json("fixed", "synthetic")


def test_unrelated_validation_does_not_fallback_due_to_echoed_input(monkeypatch):
    detail = json.dumps({"detail": [{
        "loc": ["body", "temperature2"], "msg": "Extra inputs are not permitted", "input": "guided_json",
    }]}).encode()
    sent = configure(monkeypatch, "guided_json", [HTTPError("http://localhost", 422, "bad", {}, BytesIO(detail))])
    with pytest.raises(AIRequestFailed):
        llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA)
    assert len(sent) == 1


def test_known_unsupported_parameter_is_skipped_in_next_attempt(monkeypatch):
    detail = json.dumps({"detail": [{
        "loc": ["body", "guided_json"], "msg": "Extra inputs are not permitted", "input": {},
    }]}).encode()
    sent = configure(monkeypatch, "guided_json", [
        HTTPError("http://localhost", 422, "bad", {}, BytesIO(detail)),
        reply("not JSON"),
        SUCCESS,
    ])
    retry = llm_client.RetryState()
    with pytest.raises(AIUnavailable):
        llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA, retry=retry)
    assert llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA, retry=retry) == {"color": "trang"}
    assert ["guided_json" in item for item in sent] == [True, False, False]


def test_complete_response_after_timeout_is_not_accepted(monkeypatch):
    configure(monkeypatch, "off", [SUCCESS])
    clock = iter([100.0, 130.001])
    monkeypatch.setattr(llm_client, "monotonic", lambda: next(clock))
    with pytest.raises(AIRequestFailed, match="phản hồi chậm"):
        llm_client.chat_json("fixed", "synthetic", timeout=30)


def reply(content):
    return json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": content}}]}).encode()


def test_json_budget_can_be_reserved_for_the_answer(monkeypatch):
    sent = configure(monkeypatch, "off", [SUCCESS, SUCCESS])
    monkeypatch.setattr(llm_client, "settings", replace(llm_client.settings, llm_disable_thinking=False))
    llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA)
    monkeypatch.setattr(llm_client, "settings", replace(llm_client.settings, llm_disable_thinking=True))
    llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA)
    assert "chat_template_kwargs" not in sent[0]
    assert sent[1]["chat_template_kwargs"] == {"enable_thinking": False}


def test_malformed_choice_raises_safe_error(monkeypatch):
    configure(monkeypatch, "off", [b'{"choices":["invalid"]}'])
    with pytest.raises(AIUnavailable):
        llm_client.chat_json("fixed", "synthetic")


@pytest.mark.parametrize("content", [
    '```json\n{"color":"trang"}\n```',
    '```\n{"color":"trang"}\n```',
    '  ```JSON\r\n{"color":"trang"}\r\n```  ',
    '```json{"color":"trang"}```',
    '{"color":"trang"}',
])
def test_markdown_fence_is_stripped(monkeypatch, content):
    configure(monkeypatch, "off", [reply(content)])
    assert llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA) == {"color": "trang"}


@pytest.mark.parametrize("content", ['```json\n{"color":\n```', "```json\n[1]\n```", "chữ thường ```json {} ``` thêm"])
def test_bad_fenced_content_is_safe_error(monkeypatch, content):
    configure(monkeypatch, "off", [reply(content)])
    with pytest.raises(AIUnavailable):
        llm_client.chat_json("fixed", "synthetic", json_schema=SCHEMA)
