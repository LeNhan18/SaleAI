"""Kiểm tra cấu hình endpoint giống nhau khi khởi động và khi gọi LLM."""

from urllib.parse import urlsplit


def validated_base_url(base_url: str, model: str) -> str:
    base = base_url.rstrip("/")
    try:
        parts = urlsplit(base)
        port = parts.port
        valid = (
            parts.scheme in {"http", "https"} and bool(parts.hostname)
            and (port is None or 1 <= port <= 65535)
            and parts.username is None and parts.password is None
            and parts.path == "/v1" and not any(char in base for char in "?#\\")
            and not any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in base)
            and bool(model.strip())
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Cần URL http(s)://server:port/v1 và tên model hợp lệ.")
    return parts.geturl()
