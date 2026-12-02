"""Khởi động backend local với LLM tương thích OpenAI và Zipformer, không đọc file .env."""

from __future__ import annotations

import argparse
import os

from saleai.ai.llm_url import validated_base_url


def configure(base_url: str, model: str, whisper_device: str) -> None:
    base = validated_base_url(base_url, model)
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

    # Một worker để dùng chung model Zipformer và giới hạn đồng thời trong process.
    uvicorn.run(
        "saleai.main:app", host=args.host, port=args.port, workers=1, access_log=False,
        ws_max_size=MAX_BYTES, ws_max_queue=4, ws_per_message_deflate=False,
    )


if __name__ == "__main__":
    main()
