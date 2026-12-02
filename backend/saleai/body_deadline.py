"""Hạn cố định để nhận body, không giới hạn thời gian xử lý sau khi đã nhận."""

import asyncio
from collections.abc import AsyncGenerator
from time import monotonic

from starlette.formparsers import MultiPartException
from starlette.requests import Request
from starlette.types import Message, Receive

BODY_READ_SECONDS = 10.0
BODY_TIMEOUT_DETAIL = "Gửi dữ liệu quá lâu; hãy thử lại."


class BodyDeadlineReceive:
    def __init__(self, receive: Receive) -> None:
        self.receive = receive
        self.deadline = monotonic() + BODY_READ_SECONDS
        self.finished = False

    async def __call__(self) -> Message:
        if self.finished:
            return await self.receive()
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        message = await asyncio.wait_for(self.receive(), remaining)
        if monotonic() >= self.deadline:
            raise TimeoutError
        if message["type"] == "http.disconnect" or (
            message["type"] == "http.request" and not message.get("more_body", False)
        ):
            self.finished = True
        return message


class UploadTimeout(MultiPartException):
    """Để MultiPartParser đóng các file RAM ngay cả trên Starlette cũ."""


async def upload_stream(request: Request) -> AsyncGenerator[bytes, None]:
    # Parser là bên duy nhất đọc body multipart. Proxy giữ Request.stream chuẩn,
    # chỉ giới hạn mỗi lần nhận ASGI, không đặt timeout bao quanh yield/chạy parser.
    bounded = Request(request.scope, receive=BodyDeadlineReceive(request.receive))
    try:
        async for chunk in bounded.stream():
            yield chunk
    except TimeoutError:
        raise UploadTimeout(BODY_TIMEOUT_DETAIL) from None
