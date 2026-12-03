"""Giới hạn thân request trước khi FastAPI đọc JSON vào bộ nhớ."""

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from saleai.body_deadline import BODY_TIMEOUT_DETAIL, BodyDeadlineReceive

MAX_BODY_BYTES = 64 * 1024
BODY_TOO_LARGE = "Dữ liệu gửi lên vượt quá giới hạn 64 KB."
MEDIA_UPLOADS = {"/shop/transcribe", "/shop/ocr/size-chart"}


class RequestBodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_type = headers.get("content-type", "").partition(";")[0].strip().lower()
        # Hai router upload kiểm tra kích thước khi đọc multipart và tự dọn phần đã đọc khi lỗi.
        if (
            scope["method"] == "POST" and content_type == "multipart/form-data"
            and scope["path"].removeprefix(scope.get("root_path", "")) in MEDIA_UPLOADS
        ):
            await self.app(scope, receive, send)
            return

        try:
            declared = int(headers.get("content-length", "0"))
        except ValueError:
            declared = 0
        if declared > MAX_BODY_BYTES:
            await JSONResponse(status_code=413, content={"detail": BODY_TOO_LARGE})(scope, receive, send)
            return

        received = 0
        timed_receive = BodyDeadlineReceive(receive)

        async def limited_receive() -> Message:
            nonlocal received
            try:
                message = await timed_receive()
            except TimeoutError:
                raise HTTPException(408, BODY_TIMEOUT_DETAIL, headers={"Connection": "close"}) from None
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > MAX_BODY_BYTES:
                    raise HTTPException(413, BODY_TOO_LARGE)
            return message

        await self.app(scope, limited_receive, send)
