"""Khởi động backend local với LLM tương thích OpenAI và API VietNote, không đọc file .env."""

from __future__ import annotations

import argparse
import os
from ipaddress import ip_address
from urllib.parse import urlsplit

from saleai.ai.llm_url import validated_base_url

DEFAULT_STT_URL = "https://test-ai-ocr.2bsolu.com"


def validated_stt_url(value: str) -> str:
    """Kiểm trước khi import Settings; cùng giới hạn HTTPS/root URL của adapter STT."""
    base = value.rstrip("/")
    try:
        parts = urlsplit(base)
        loopback = parts.hostname == "localhost"
        try:
            loopback = loopback or ip_address(parts.hostname or "").is_loopback
        except ValueError:
            pass
        valid = (
            bool(parts.hostname) and (parts.scheme == "https" or parts.scheme == "http" and loopback)
            and parts.path == "" and parts.username is None and parts.password is None
            and (parts.port is None or 1 <= parts.port <= 65535)
            and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in base)
            and not any(c in base for c in "?#\\")
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Cần URL HTTPS của dịch vụ STT, không kèm đường dẫn hoặc thông tin đăng nhập.")
    return parts.geturl()


def configure(base_url: str, model: str, stt_url: str | None = None) -> None:
    base = validated_base_url(base_url, model)
    speech_base = validated_stt_url(stt_url if stt_url is not None else (
        os.getenv("STT_REMOTE_BASE_URL") or DEFAULT_STT_URL
    ))
    os.environ.update(
        AI_MODE="live", LLM_BASE_URL=base, LLM_MODEL_NAME=model,
        STT_STREAM_PROVIDER="remote", STT_REMOTE_BASE_URL=speech_base,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("LLM_BASE_URL", ""), help="URL LLM kết thúc bằng /v1")
    parser.add_argument("--model", default=os.getenv("LLM_MODEL_NAME", "qwen2.5-7b"))
    parser.add_argument(
        "--stt-url", default=os.getenv("STT_REMOTE_BASE_URL") or DEFAULT_STT_URL,
        help="Domain HTTPS của API VietNote",
    )
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 để điện thoại trong LAN truy cập")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        configure(args.base_url, args.model, args.stt_url)
    except ValueError as exc:
        parser.error(str(exc))

    import uvicorn

    from saleai.ai.stt import MAX_BYTES

    # Một worker để giữ chung giới hạn nhận giọng nói trong process; model chạy ở API VietNote.
    uvicorn.run(
        "saleai.main:app", host=args.host, port=args.port, workers=1, access_log=False,
        ws_max_size=MAX_BYTES, ws_max_queue=4, ws_per_message_deflate=False,
    )


if __name__ == "__main__":
    main()
