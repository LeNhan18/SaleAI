"""Định danh request từ cookie; không tin user_id/anon_id do client chọn."""

from __future__ import annotations

import hmac
from urllib.parse import urlsplit

from fastapi import Request, Response

from saleai.config import Settings
from saleai.core.account import SESSION_TTL_SECONDS
from saleai.services.accounts import AccountService, Identity, fail


def allowed_origins(config: Settings) -> set[str]:
    configured = {value.strip().rstrip("/") for value in config.cors_origins.split(",") if value.strip()}
    if not configured:
        return {"http://localhost:3000", "http://127.0.0.1:3000"}
    result = set()
    for value in configured:
        try:
            parsed = urlsplit(value)
            if (parsed.scheme in {"http", "https"} and parsed.hostname and "*" not in value
                    and parsed.username is None and parsed.password is None and parsed.path == ""
                    and not parsed.query and not parsed.fragment and (parsed.port is None or 1 <= parsed.port <= 65535)
                    and not any(c.isspace() or ord(c) < 32 for c in value)):
                result.add(value)
        except ValueError:
            pass
    return result


def check_origin(request: Request) -> None:
    if request.headers.get("origin") not in allowed_origins(request.app.state.settings):
        raise fail(403, "Nguồn yêu cầu chưa được cho phép.")


def check_login_request(request: Request) -> None:
    check_origin(request)
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise fail(415, "Đăng nhập cần dữ liệu JSON.")
    if request.headers.get("x-saleai-client") != "web":
        raise fail(403, "Thiếu xác nhận ứng dụng khi đăng nhập.")


def client_ip(request: Request) -> str:
    # Chỉ dùng địa chỉ do ASGI/trusted proxy cung cấp, không tin X-Forwarded-For từ client.
    return request.client.host if request.client else "unknown"


def optional_identity(request: Request, mutation: bool = False) -> Identity | None:
    service: AccountService = request.app.state.accounts
    raw = request.cookies.get(service.cookie_name)
    if raw is None:
        return None
    identity = service.resolve_session(raw)
    if identity is None:
        raise fail(401, "Phiên đăng nhập đã hết hạn; vui lòng đăng nhập lại.")
    if mutation:
        check_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if len(supplied) != 64 or not hmac.compare_digest(supplied.encode(), identity.csrf_token.encode()):
            raise fail(403, "Phiên yêu cầu chưa hợp lệ; hãy tải lại trang.")
    return identity


def require_identity(request: Request, mutation: bool = False) -> Identity:
    identity = optional_identity(request, mutation)
    if identity is None:
        raise fail(401, "Bạn cần đăng nhập để truy cập dữ liệu này.")
    return identity


def set_cookie(response: Response, service: AccountService, raw: str) -> None:
    response.set_cookie(service.cookie_name, raw, max_age=SESSION_TTL_SECONDS, path="/",
                        secure=service.config.auth_cookie_secure, httponly=True, samesite="lax")
    response.headers["Cache-Control"] = "no-store"


def clear_cookie(response: Response, service: AccountService) -> None:
    response.delete_cookie(service.cookie_name, path="/", secure=service.config.auth_cookie_secure,
                           httponly=True, samesite="lax")
    response.headers["Cache-Control"] = "no-store"


def forget_account(request: Request, user_id: str) -> None:
    shop = getattr(request.app.state, "shop", None)
    forget = getattr(shop, "forget_account", None)
    if forget is not None:
        forget(user_id)
