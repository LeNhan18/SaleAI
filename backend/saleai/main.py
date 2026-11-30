"""FastAPI app. Chạy local: uvicorn saleai.main:app --reload (AI_MODE=mock mặc định)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from saleai.config import settings

app = FastAPI(title="SaleAI API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?",
    allow_methods=["*"],
    allow_headers=["*"],
)

# Codex: include các router trong saleai/routers/ tại đây (shop, profile, demo) theo docs/api-contract.md.


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ai_mode": settings.ai_mode}
