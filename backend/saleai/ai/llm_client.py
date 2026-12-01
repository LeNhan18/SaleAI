"""Gọi LLM tương thích OpenAI (vLLM tự host). Endpoint chỉ lấy từ cấu hình backend; không log nội dung hay khoá."""

from __future__ import annotations

import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from saleai.ai.errors import AIUnavailable
from saleai.config import settings

logger = logging.getLogger(__name__)


def _unsupported(error: HTTPError, parameter: str) -> bool:
    if error.code not in {400, 422}:
        return False
    detail = error.read(8192).decode("utf-8", errors="replace").casefold()
    return parameter in detail and any(marker in detail for marker in (
        "unknown", "unrecognized", "unsupported", "not supported", "unexpected", "extra inputs", "not permitted",
    ))


def _strip_fence(content: str) -> str:
    """Một số model bọc JSON trong rào markdown ```json ... ```; bóc ra trước khi parse."""
    match = re.fullmatch(r"\s*```[A-Za-z0-9_-]*\s*(.*?)\s*```\s*", content, re.DOTALL)
    return match.group(1) if match else content


def _post(payload: dict, headers: dict[str, str], timeout: int) -> bytes:
    request = Request(endpoint(), data=json.dumps(payload).encode(), headers=headers, method="POST")
    with build_opener(_NoRedirect()).open(request, timeout=timeout) as response:
        return response.read(200_001)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def endpoint() -> str:
    base = settings.llm_base_url.rstrip("/")
    try:
        parts = urlsplit(base)
        valid = (
            parts.scheme in {"http", "https"} and bool(parts.hostname)
            and not parts.username and not parts.password and not parts.query and not parts.fragment
            and parts.path == "/v1" and not any(c.isspace() or c == "\\" for c in base)
            and bool(settings.llm_model_name.strip())
        )
    except ValueError:
        valid = False
    if not valid:
        raise AIUnavailable("Kết nối AI chưa được cấu hình hợp lệ; vui lòng thử lại sau.")
    return base + "/chat/completions"


def chat_json(system: str, user: str, *, max_tokens: int = 800, timeout: int = 30,
              json_schema: dict | None = None) -> dict:
    """Trả dict JSON. json_schema → bật structured output của vLLM (guided decoding)."""
    if len(user) > 8_000:
        raise AIUnavailable("Yêu cầu quá dài; vui lòng nói ngắn hơn.")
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
        raise AIUnavailable("Cấu hình JSON của AI chưa hợp lệ.")
    if mode != "off":
        payload.pop("response_format")
        # extra_body của SDK được ghép vào top-level JSON khi gửi HTTP trực tiếp.
        payload[mode] = json_schema if mode == "guided_json" else {"json": json_schema}
    try:
        try:
            raw = _post(payload, headers, timeout)
        except HTTPError as exc:
            fallback = mode != "off" and (exc.code >= 500 or _unsupported(exc, mode))
            exc.close()
            if not fallback:
                raise
            logger.warning("Server không hỗ trợ hoặc lỗi với JSON constraint đã chọn; dùng định dạng JSON hiện tại.")
            raw = _post(ordinary, headers, timeout)
        if len(raw) > 200_000:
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
        raise AIUnavailable("Chưa kết nối được AI; vui lòng thử lại sau.") from None
    except (TimeoutError, URLError):
        raise AIUnavailable("AI phản hồi chậm; vui lòng thử lại.") from None
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise AIUnavailable("AI chưa trả được kết quả hợp lệ; vui lòng thử lại.") from None
