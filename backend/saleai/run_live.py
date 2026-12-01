"""Khởi động backend local với AI thật (vLLM + faster-whisper), không đọc file .env."""

from __future__ import annotations

import argparse
import os
from urllib.parse import urlsplit


def configure(base_url: str, model: str, whisper_device: str) -> None:
    base = base_url.rstrip("/")
    try:
        parts = urlsplit(base)
        valid = (
            parts.scheme in {"http", "https"} and bool(parts.hostname)
            and not parts.username and not parts.password and not parts.query and not parts.fragment
            and parts.path == "/v1" and not any(c.isspace() or c == "\\" for c in base)
        )
    except ValueError:
        valid = False
    if not valid or not model.strip():
        raise ValueError("Cần URL http(s)://server:port/v1 và tên model hợp lệ.")
    os.environ.update(AI_MODE="live", LLM_BASE_URL=base, LLM_MODEL_NAME=model, WHISPER_DEVICE=whisper_device)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("LLM_BASE_URL", ""), help="URL vLLM kết thúc bằng /v1")
    parser.add_argument("--model", default=os.getenv("LLM_MODEL_NAME", "qwen2.5-7b"))
    parser.add_argument("--whisper-device", default=os.getenv("WHISPER_DEVICE", "cuda"))
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 để điện thoại trong LAN truy cập")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        configure(args.base_url, args.model, args.whisper_device)
    except ValueError as exc:
        parser.error(str(exc))

    import uvicorn

    from saleai.ai.stt import MAX_BYTES

    # Một worker để không nạp nhiều bản model whisper vào GPU.
    uvicorn.run(
        "saleai.main:app", host=args.host, port=args.port, workers=1, access_log=False,
        ws_max_size=MAX_BYTES, ws_max_queue=4, ws_per_message_deflate=False,
    )


if __name__ == "__main__":
    main()
