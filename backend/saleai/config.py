"""Cấu hình đọc từ biến môi trường của tiến trình. Không đọc .env, không hard-code khoá hay endpoint."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_ORIGINS = r"http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?"


def _today_override() -> date | None:
    raw = os.getenv("SALEAI_TODAY", "").strip()
    return date.fromisoformat(raw) if raw else None


@dataclass(frozen=True)
class Settings:
    # mock: intent/tóm tắt theo mẫu cố định, không gọi LLM/whisper (dựng UI, chạy test)
    ai_mode: str = os.getenv("AI_MODE", "mock")
    llm_base_url: str = os.getenv("LLM_BASE_URL", "")
    llm_model_name: str = os.getenv("LLM_MODEL_NAME", "qwen2.5-7b")
    llm_max_concurrent: int = int(os.getenv("LLM_MAX_CONCURRENT", "2"))
    llm_disable_thinking: bool = os.getenv("LLM_DISABLE_THINKING", "0") == "1"
    llm_structured_mode: str = os.getenv(
        "LLM_STRUCTURED_MODE", "guided_json" if os.getenv("LLM_GUIDED_JSON", "0") == "1" else "off",
    )
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""), repr=False)
    # Tương thích cấu hình cũ; SaleAI hiện chỉ suy luận bằng Zipformer.
    whisper_model: str = os.getenv("WHISPER_MODEL", "large-v3-turbo")
    whisper_device: str = os.getenv("WHISPER_DEVICE", "cuda")
    whisper_compute_type: str = os.getenv("WHISPER_COMPUTE_TYPE", "default")
    whisper_cpu_threads: int = int(os.getenv("WHISPER_CPU_THREADS", "0"))
    catalog_dir: Path = Path(os.getenv("CATALOG_DIR", str(REPO_ROOT / "data" / "catalog")))
    catalog_mode: str = field(default_factory=lambda: os.getenv("SALEAI_CATALOG", "mock"))
    db_path: Path = Path(os.getenv("DB_PATH", str(REPO_ROOT / "backend" / ".data" / "saleai.sqlite3")))
    demo_mode: bool = os.getenv("DEMO_MODE", "0") == "1"
    semantic_matching: bool = os.getenv("SEMANTIC_MATCHING", "0") == "1"
    stt_max_concurrent: int = int(os.getenv("STT_MAX_CONCURRENT", "2"))
    stt_stream_provider: str = os.getenv("STT_STREAM_PROVIDER", "zipformer")
    stt_remote_base_url: str = os.getenv("STT_REMOTE_BASE_URL", "")
    stt_api_key: str = field(default_factory=lambda: os.getenv("STT_API_KEY", ""), repr=False)
    zipformer_model_dir: str = os.getenv("ZIPFORMER_MODEL_DIR", "")
    cors_origins: str = os.getenv("CORS_ORIGINS", "")
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
    ocr_enabled: bool = os.getenv("OCR_ENABLED", "0") == "1"
    ocr_provider: str = os.getenv("OCR_PROVIDER", "local")
    ocr_layout_model_dir: str = os.getenv("OCR_LAYOUT_MODEL_DIR", "")
    ocr_vl_model_dir: str = os.getenv("OCR_VL_MODEL_DIR", "")
    today: date | None = field(default_factory=_today_override)


settings = Settings()


def today() -> date:
    """Hôm nay theo giờ Việt Nam; ghim bằng SALEAI_TODAY khi test/quay demo."""
    if settings.today:
        return settings.today
    from datetime import datetime, timedelta, timezone

    return datetime.now(timezone(timedelta(hours=7))).date()
