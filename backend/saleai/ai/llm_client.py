"""Gọi LLM tương thích OpenAI (vLLM tự host). Endpoint chỉ lấy từ cấu hình backend; không log nội dung hay khoá."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from http.client import HTTPException
from io import BytesIO
from math import isfinite
from threading import BoundedSemaphore
from time import monotonic
from urllib.error import HTTPError, URLError

import httpx

from saleai.ai.errors import AIRequestFailed, AIUnavailable
from saleai.ai.llm_url import validated_base_url
from saleai.config import settings

logger = logging.getLogger(__name__)
MAX_RESPONSE_BYTES = 200_000
_requests = BoundedSemaphore(max(1, settings.llm_max_concurrent))
_UNSUPPORTED = (
    "unknown", "unrecognized", "unsupported", "not supported", "unexpected", "extra inputs", "not permitted",
)


@dataclass
class RetryState:
    skip_structured_output: bool = False


def _unsupported(error: HTTPError, parameter: str) -> bool:
    if error.code not in {400, 422}:
        return False
    raw = error.read(8192).decode("utf-8", errors="replace")
    try:
        decoded = json.loads(raw)
    except (ValueError, RecursionError):
        decoded = raw
    detail = decoded
    if isinstance(decoded, dict):
        detail = decoded.get("error", decoded.get("detail", decoded.get("message")))
    if isinstance(detail, list):
        for row in detail:
            if not isinstance(row, dict) or not isinstance((loc := row.get("loc")), list):
                continue
            if loc and loc[-1] == parameter and _unsupported_message(row.get("msg")):
                return True
        return False
    if isinstance(detail, dict):
        key = detail.get("param")
        message = detail.get("message")
        if key is not None:
            return key == parameter and _unsupported_message(message)
        return _unsupported_text(message, parameter)
    return _unsupported_text(detail, parameter)


def _unsupported_message(value: object) -> bool:
    return isinstance(value, str) and any(marker in value.casefold() for marker in _UNSUPPORTED)


def _unsupported_text(value: object, parameter: str) -> bool:
    return isinstance(value, str) and parameter in value.casefold() and _unsupported_message(value)


def _strip_fence(content: str) -> str:
    """Một số model bọc JSON trong rào markdown ```json ... ```; bóc ra trước khi parse."""
    match = re.fullmatch(r"\s*```[A-Za-z0-9_-]*\s*(.*?)\s*```\s*", content, re.DOTALL)
    return match.group(1) if match else content


def _post(payload: dict, headers: dict[str, str], timeout: float) -> bytes:
    return asyncio.run(_post_async(payload, headers, timeout))


async def _post_async(payload: dict, headers: dict[str, str], timeout: float) -> bytes:
    url = endpoint()
    try:
        # Bao gồm kết nối, header và mọi chunk; socket idle timeout riêng không
        # chặn được server gửi nhỏ giọt. Hủy và đóng transport khi hết hạn.
        async with asyncio.timeout(timeout), httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            async with client.stream(
                "POST", url, json=payload, headers={**headers, "Accept-Encoding": "identity"},
            ) as response:
                if response.headers.get("Content-Encoding", "identity").strip().casefold() != "identity":
                    raise HTTPException("Unexpected model response encoding")
                success = 200 <= response.status_code < 300
                limit = MAX_RESPONSE_BYTES + 1 if success else 8192
                raw = bytearray()
                async for chunk in response.aiter_raw():
                    raw.extend(chunk[:limit - len(raw)])
                    if len(raw) == limit:
                        break
                if not success:
                    # Giữ HTTPError cho chính sách fallback hiện có; body lỗi chỉ
                    # còn bản sao RAM đã giới hạn, không đọc tiếp từ socket.
                    raise HTTPError(url, response.status_code, "Model request failed", response.headers, BytesIO(raw))
                expected = response.headers.get("Content-Length")
                if expected is not None and len(raw) <= MAX_RESPONSE_BYTES:
                    expected = expected.strip()
                    try:
                        complete = expected.isdecimal() and int(expected) == len(raw)
                    except ValueError:
                        complete = False
                    if not complete:
                        raise HTTPException("Incomplete model response")
                return bytes(raw)
    except httpx.TimeoutException:
        raise TimeoutError from None
    except (httpx.HTTPError, httpx.InvalidURL):
        raise URLError("Model transport failed") from None


def endpoint() -> str:
    try:
        base = validated_base_url(settings.llm_base_url, settings.llm_model_name)
    except ValueError:
        raise AIRequestFailed("Kết nối AI chưa được cấu hình hợp lệ; vui lòng thử lại sau.") from None
    return base + "/chat/completions"


def chat_json(system: str, user: str, *, max_tokens: int = 800, timeout: float = 30,
              json_schema: dict | None = None, retry: RetryState | None = None) -> dict:
    """Gọi model với giới hạn đồng thời trong từng process."""
    try:
        valid_timeout = (not isinstance(timeout, bool) and isinstance(timeout, int | float)
                         and isfinite(timeout) and timeout > 0)
    except OverflowError:
        valid_timeout = False
    if not valid_timeout:
        raise AIRequestFailed("Cấu hình thời gian chờ AI chưa hợp lệ.")
    if not _requests.acquire(blocking=False):
        raise AIRequestFailed("AI đang xử lý nhiều yêu cầu; vui lòng thử lại sau vài giây.")
    try:
        return _chat_json(system, user, max_tokens=max_tokens, timeout=timeout, json_schema=json_schema, retry=retry)
    finally:
        _requests.release()


def _chat_json(system: str, user: str, *, max_tokens: int, timeout: float,
               json_schema: dict | None, retry: RetryState | None) -> dict:
    """Trả dict JSON. json_schema → bật structured output của vLLM (guided decoding)."""
    if len(user) > 8_000:
        raise AIRequestFailed("Yêu cầu quá dài; vui lòng nói ngắn hơn.")
    response_format: dict = {"type": "json_object"}
    if json_schema is not None:
        response_format = {"type": "json_schema", "json_schema": {"name": "output", "schema": json_schema}}
    payload = {
        "model": settings.llm_model_name, "temperature": 0, "max_tokens": max_tokens,
        "response_format": response_format,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    if settings.llm_disable_thinking:
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    ordinary = payload.copy()
    mode = settings.llm_structured_mode if settings.ai_mode == "live" and json_schema is not None else "off"
    if mode not in {"off", "guided_json", "structured_outputs"}:
        raise AIRequestFailed("Cấu hình JSON của AI chưa hợp lệ.")
    if retry is not None and retry.skip_structured_output:
        mode = "off"
    if mode != "off":
        payload.pop("response_format")
        # extra_body của SDK được ghép vào top-level JSON khi gửi HTTP trực tiếp.
        payload[mode] = json_schema if mode == "guided_json" else {"json": json_schema}
    started = monotonic()
    try:
        try:
            raw = _post(payload, headers, timeout)
        except HTTPError as exc:
            with exc:
                unsupported = mode != "off" and _unsupported(exc, mode)
                fallback = mode != "off" and (exc.code >= 500 or unsupported)
            if not fallback:
                raise
            if unsupported and retry is not None:
                retry.skip_structured_output = True
            remaining = timeout - (monotonic() - started)
            if remaining <= 0:
                raise TimeoutError from None
            logger.warning("Server không hỗ trợ hoặc lỗi với JSON constraint đã chọn; dùng định dạng JSON hiện tại.")
            raw = _post(ordinary, headers, remaining)
        if monotonic() - started >= timeout:
            raise TimeoutError
        if len(raw) > MAX_RESPONSE_BYTES:
            raise AIUnavailable("Phản hồi AI quá lớn.")
        data = json.loads(raw)
        choice = data["choices"][0]
        if not isinstance(choice, dict):
            raise AIUnavailable("AI chưa trả được kết quả hợp lệ.")
        if choice.get("finish_reason") != "stop":
            raise AIUnavailable("AI chưa trả lời xong; vui lòng thử lại.")
        result = json.loads(_strip_fence(choice["message"]["content"]))
        if not isinstance(result, dict):
            raise AIUnavailable("AI chưa trả được JSON hợp lệ.")
        return result
    except HTTPError as exc:
        exc.close()
        raise AIRequestFailed("Chưa kết nối được AI; vui lòng thử lại sau.") from None
    except (TimeoutError, URLError):
        raise AIRequestFailed("AI phản hồi chậm; vui lòng thử lại.") from None
    except (OSError, HTTPException):
        raise AIRequestFailed("Chưa kết nối được AI; vui lòng thử lại sau.") from None
    except (ValueError, KeyError, IndexError, TypeError, RecursionError):
        raise AIUnavailable("AI chưa trả được kết quả hợp lệ; vui lòng thử lại.") from None
