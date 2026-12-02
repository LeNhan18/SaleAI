"""WebSocket MediaRecorder dành cho trợ lý mua sắm."""

from __future__ import annotations

import asyncio
import json
import re

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from saleai.ai import stt, stt_stream
from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.config import DEV_ORIGINS
from saleai.services.intent import DEMO_TEXT
from saleai.services.ratelimit import MESSAGE

router = APIRouter(prefix="/shop")
MOCK_MESSAGE = "Chế độ thử không nhận giọng nói, hãy gõ yêu cầu."


def _allowed_origin(socket: WebSocket) -> bool:
    origin = socket.headers.get("origin")
    if origin is None:
        return True
    scheme = "https" if socket.url.scheme == "wss" else "http"
    if origin == f"{scheme}://{socket.headers.get('host')}":
        return True
    configured = socket.app.state.settings.cors_origins
    if configured:
        return origin in {value.strip().rstrip("/") for value in configured.split(",")}
    return re.fullmatch(DEV_ORIGINS, origin) is not None


async def _receive(socket: WebSocket) -> bytes | None:
    message = await socket.receive()
    if message["type"] == "websocket.disconnect":
        raise WebSocketDisconnect(message.get("code", 1000))
    data = message.get("bytes")
    if data:
        return data
    control = message.get("text") or ""
    if len(control) <= 64:
        try:
            if json.loads(control) == {"type": "stop"}:
                return None
        except (ValueError, RecursionError):
            pass
    raise AudioInputError("Hãy gửi từng đoạn âm thanh hoặc lệnh dừng.")


async def _session(socket: WebSocket) -> None:
    audio = stt_stream.AudioBuffer()
    tasks = []
    try:
        async with asyncio.timeout_at(asyncio.get_running_loop().time() + stt.MAX_SECONDS):
            first = await _receive(socket)
            if first and first.startswith(b"\x1aE\xdf\xa3"):
                media_format = "webm"
            elif first and first.startswith(b"OggS"):
                media_format = "ogg"
            else:
                raise AudioInputError("Hãy gửi âm thanh WebM hoặc Ogg hợp lệ.")
            audio.feed(first)

            async def receive_more() -> None:
                while (chunk := await _receive(socket)) is not None:
                    audio.feed(chunk)
                audio.finish()
                # Tiếp tục theo dõi kết nối trong lúc model xử lý phần âm thanh cuối.
                while await _receive(socket) is None:
                    pass
                raise AudioInputError("Đã dừng nhận âm thanh cho lượt này.")

            async def recognize() -> None:
                loop = asyncio.get_running_loop()

                def send_partial(text: str) -> None:
                    if audio.cancelled:
                        return
                    # Gửi theo thứ tự, áp backpressure nếu trình duyệt đọc chậm.
                    future = asyncio.run_coroutine_threadsafe(socket.send_json({"type": "partial", "text": text}), loop)
                    try:
                        future.result(timeout=5)
                    except TimeoutError:
                        future.cancel()
                        raise

                config = socket.app.state.settings
                result = await asyncio.to_thread(stt_stream.recognize, audio, media_format, config, send_partial)
                await socket.send_json(
                    {"type": "final", "text": result.transcript, "duration_ms": result.duration_ms},
                )

            incoming = asyncio.create_task(receive_more())
            recognition = asyncio.create_task(recognize())
            tasks.extend((incoming, recognition))
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            if incoming in done:
                incoming.result()
            await recognition
    finally:
        audio.finish(cancel=True)
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@router.websocket("/transcribe/stream")
async def transcribe_stream(socket: WebSocket) -> None:
    if not _allowed_origin(socket):
        await socket.close(code=1008)
        return
    await socket.accept()
    config = socket.app.state.settings
    ip = socket.client.host if socket.client else "unknown"
    slot = None
    try:
        if not socket.app.state.limiter.allow(ip, None):
            raise AIUnavailable(MESSAGE)
        if config.ai_mode == "mock":
            if not config.demo_mode:
                raise AudioInputError(MOCK_MESSAGE)
            await asyncio.sleep(0.15)
            await socket.send_json({"type": "final", "text": DEMO_TEXT, "duration_ms": 3400})
        else:
            sessions = socket.app.state.voice_sessions
            if not sessions.acquire(blocking=False):
                raise AIUnavailable(stt.BUSY_MESSAGE)
            slot = sessions
            await _session(socket)
        await socket.close()
    except (AIUnavailable, AudioInputError, ServiceBusy, TimeoutError) as exc:
        detail = "Phiên nhận giọng nói tối đa 60 giây." if isinstance(exc, TimeoutError) else str(exc)
        try:
            await socket.send_json({"type": "error", "detail": detail})
            await socket.close(code=1008)
        except (OSError, WebSocketDisconnect):
            return
    except (OSError, WebSocketDisconnect):
        return
    finally:
        if slot is not None:
            slot.release()
