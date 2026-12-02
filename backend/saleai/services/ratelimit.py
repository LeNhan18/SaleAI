"""Giới hạn tần suất trong bộ nhớ (cửa sổ trượt 60 giây), không thêm thư viện, không lưu xuống đĩa."""

from __future__ import annotations

import json
from collections import OrderedDict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request

WINDOW = 60.0
MESSAGE = "Bạn thao tác hơi nhanh, thử lại sau vài giây nhé."
MAX_KEYS = 20000
IP_FACTOR = 4  # Trần theo IP riêng, để đổi anon_id liên tục không né được giới hạn.


class RateLimiter:
    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: OrderedDict[tuple[str, str | None], deque[float]] = OrderedDict()
        self._lock = Lock()

    def _take(self, key: tuple[str, str | None], limit: int, now: float) -> bool:
        hits = self._hits.get(key)
        if hits is None:
            if len(self._hits) >= MAX_KEYS:
                return False
            hits = self._hits[key] = deque()
        while hits and now - hits[0] >= WINDOW:
            hits.popleft()
        if len(hits) >= limit:
            return False
        hits.append(now)
        self._hits.move_to_end(key)
        return True

    def allow(self, ip: str, anon_id: str | None) -> bool:
        if self.per_minute <= 0:
            return True
        with self._lock:
            now = monotonic()
            while self._hits:
                key, hits = next(iter(self._hits.items()))
                if now - hits[-1] < WINDOW:
                    break
                del self._hits[key]
            if not self._take((ip, None), self.per_minute * IP_FACTOR, now):
                return False
            return anon_id is None or self._take((ip, anon_id), self.per_minute, now)


async def _anon_id(request: Request) -> str | None:
    if not request.headers.get("content-type", "").lower().startswith("application/json"):
        return None  # multipart (giọng nói/ảnh) chỉ tính theo IP, không đọc thân yêu cầu.
    try:
        body = json.loads(await request.body())
    except (ValueError, RecursionError):
        return None
    value = body.get("anon_id") if isinstance(body, dict) else None
    return value[:64] if isinstance(value, str) else None


async def rate_limit(request: Request) -> None:
    limiter: RateLimiter = request.app.state.limiter
    ip = request.client.host if request.client else "unknown"
    if not limiter.allow(ip, await _anon_id(request)):
        raise HTTPException(429, MESSAGE, headers={"Retry-After": "10"})
