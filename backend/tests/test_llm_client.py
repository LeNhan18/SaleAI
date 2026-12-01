import json
from dataclasses import replace
from io import BytesIO
from urllib.error import HTTPError

import pytest

from saleai.ai import llm_client
from saleai.ai.errors import AIUnavailable
from saleai.config import settings

SCHEMA = {"type": "object", "properties": {"color": {"enum": ["trang"]}}}
SUCCESS = json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": '{"color":"trang"}'}}]}).encode()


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
            return BytesIO(result)

    monkeypatch.setattr(llm_client, "build_opener", lambda *a: Opener())
    return sent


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
