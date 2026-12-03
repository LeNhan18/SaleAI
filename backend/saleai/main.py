"""FastAPI app. Chạy local: uvicorn saleai.main:app --reload (AI_MODE=mock mặc định)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from threading import BoundedSemaphore

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from saleai.adapters.mock_catalog import MockMarketplaceAdapter
from saleai.adapters.woocommerce import WooCommerceCatalog
from saleai.config import Settings, settings
from saleai.middleware import AccountPrivacyHeaders, RequestBodyLimit
from saleai.routers import (
    account,
    auth,
    demo,
    marketplaces,
    ocr,
    outfit,
    profile,
    shop,
    storefront,
    voice,
    voice_stream,
)
from saleai.services import profiles
from saleai.services.accounts import AccountService
from saleai.services.auth import allowed_origins
from saleai.services.ratelimit import RateLimiter
from saleai.services.shop import ShopService


def create_app(config: Settings = settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = profiles.initialize(config.db_path)
        app.state.engine = engine
        app.state.accounts = AccountService(engine, config)
        catalog = WooCommerceCatalog() if config.catalog_mode == "live" else None
        app.state.shop = ShopService(MockMarketplaceAdapter(config.catalog_dir), engine, config, catalog)
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(title="SaleAI API", version="0.1.0", lifespan=lifespan)
    application.state.settings = config
    application.state.limiter = RateLimiter(config.rate_limit_per_minute)
    application.state.voice_sessions = BoundedSemaphore(max(1, config.stt_max_concurrent))
    application.add_middleware(RequestBodyLimit)
    # Cookie sessions require exact origins; development origins are explicitly bounded too.
    application.add_middleware(
        CORSMiddleware, allow_origins=allowed_origins(config), allow_credentials=True,
        allow_methods=["*"], allow_headers=["*"],
    )
    application.add_middleware(AccountPrivacyHeaders)
    application.include_router(auth.router)
    application.include_router(account.router)
    application.include_router(shop.router)
    application.include_router(profile.router)
    application.include_router(demo.router)
    application.include_router(voice.router)
    application.include_router(voice_stream.router)
    application.include_router(ocr.router)
    application.include_router(marketplaces.router)
    application.include_router(storefront.router)
    application.include_router(outfit.router)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "Dữ liệu chưa hợp lệ; vui lòng kiểm tra lại."})

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "ai_mode": config.ai_mode}

    return application


app = create_app()
