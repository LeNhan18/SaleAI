"""Test luôn ở chế độ mock và ghim ngày; không gọi LLM/whisper thật."""

import os

os.environ.setdefault("AI_MODE", "mock")
os.environ.setdefault("SALEAI_TODAY", "2026-12-04")
os.environ.setdefault("DEMO_MODE", "1")
