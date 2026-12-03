"""HTTP/WSS STT: không lưu audio, không log transcript, không tải model local."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from contextlib import closing
from ipaddress import ip_address
from threading import Event, Thread
from time import monotonic
from urllib.parse import urlsplit

import httpx

from saleai.ai import stt, stt_audio
from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.ai.stt_stream import RATE, AudioBuffer
from saleai.config import Settings
from saleai.schemas.shop import TranscribeResponse

REQUEST_TIMEOUT = 25.0
MAX_RESPONSE = 64_000
MAX_TEXT = 8000
UNAVAILABLE = "Chưa kết nối được dịch vụ nhận giọng nói; hãy thử lại hoặc gõ yêu cầu."
BAD_RESPONSE = "Dịch vụ nhận giọng nói trả kết quả chưa hợp lệ; hãy thử lại."
CANCELLED = "Đã dừng nhận âm thanh cho lượt này."
# websockets DEBUG có thể ghi frame audio/text. Logger riêng này không phát log.
TRANSPORT_LOGGER = logging.Logger("saleai.stt.remote.transport")
TRANSPORT_LOGGER.disabled = True


def endpoint(config: Settings, suffix: str, *, websocket: bool = False) -> str:
    base = config.stt_remote_base_url.rstrip("/")
    try:
        parts = urlsplit(base)
        host = parts.hostname
        loopback = host == "localhost"
        try:
            loopback = loopback or ip_address(host or "").is_loopback
        except ValueError:
            pass
        valid = (
            bool(host) and (parts.scheme == "https" or parts.scheme == "http" and loopback)
            and parts.path == "" and parts.username is None and parts.password is None
            and (parts.port is None or 1 <= parts.port <= 65535)
            and not any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in base)
            and not any(c in base for c in "?#\\")
        )
    except ValueError:
        valid = False
    if not valid:
        raise AIUnavailable("Cần cấu hình STT_REMOTE_BASE_URL là domain HTTPS của dịch vụ STT.")
    scheme = ("wss" if parts.scheme == "https" else "ws") if websocket else parts.scheme
    return parts._replace(scheme=scheme, path="/api/stt/" + suffix).geturl()


def headers(config: Settings) -> dict[str, str]:
    key = config.stt_api_key
    if any(ord(c) < 32 or ord(c) == 127 for c in key):
        raise AIUnavailable("Khóa nhận dạng giọng nói chưa hợp lệ.")
    return {"X-API-Key": key} if key else {}


def _text(value: object) -> str:
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise AIUnavailable(BAD_RESPONSE)
    return value.strip()


async def _post(payload: bytes, config: Settings) -> str:
    url = endpoint(config, "transcribe")
    auth = headers(config)
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT), httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT, follow_redirects=False, trust_env=False,
        ) as client, client.stream(
            "POST", url, files={"file": ("audio.wav", payload, "audio/wav")},
            headers={**auth, "Accept-Encoding": "identity"},
        ) as response:
            if response.status_code in {429, 503}:
                raise ServiceBusy(stt.BUSY_MESSAGE)
            if response.status_code != 200:
                raise AIUnavailable(UNAVAILABLE)
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise AIUnavailable(BAD_RESPONSE)
            raw = bytearray()
            async for chunk in response.aiter_raw():
                if len(raw) + len(chunk) > MAX_RESPONSE:
                    raise AIUnavailable(BAD_RESPONSE)
                raw.extend(chunk)
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("status") not in (None, "ok", "success"):
            raise AIUnavailable(BAD_RESPONSE)
        return _text(data.get("text"))
    except (TimeoutError, httpx.HTTPError):
        raise AIUnavailable(UNAVAILABLE) from None
    except (ValueError, RecursionError):
        raise AIUnavailable(BAD_RESPONSE) from None


def transcribe_remote(audio: AudioBuffer, media_format: str, config: Settings) -> TranscribeResponse:
    # Kiểm cấu hình trước khi giải mã; kết quả duration chỉ lấy từ mẫu đã giải mã.
    endpoint(config, "transcribe")
    payload, duration_ms = stt_audio.wav_bytes(audio, media_format)
    text = asyncio.run(_post(payload, config))
    if not text:
        raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
    return TranscribeResponse(transcript=text, duration_ms=duration_ms)


def _open_stream(url: str, auth: dict[str, str]):
    from websockets.sync.client import reconnect

    class DirectConnection(reconnect):
        def process_redirect(self, error):
            # Chặn trước handshake thứ hai: không chuyển key/audio sang origin khác.
            return error

    return DirectConnection(
        url, additional_headers=auth, open_timeout=8, close_timeout=1, proxy=None,
        compression=None, max_size=MAX_RESPONSE, max_queue=4, logger=TRANSPORT_LOGGER,
    ).connect()


def recognize_remote(
    audio: AudioBuffer, media_format: str, config: Settings, partial: Callable[[str], None],
) -> TranscribeResponse:
    deadline = monotonic() + stt.MAX_SECONDS
    url = endpoint(config, "stream", websocket=True)
    auth = headers(config)
    stopped = Event()
    state: dict = {"samples": 0, "error": None}
    worker = None
    socket = None

    def send_audio() -> None:
        try:
            with closing(stt_audio.pcm_bytes(audio, media_format, floating=True)) as blocks:
                for block in blocks:
                    if stopped.is_set() or audio.cancelled:
                        return
                    state["samples"] += len(block) // 4
                    socket.send(block)
            # Dịch vụ chốt segment theo khoảng lặng. Không đoán lệnh stop của upstream.
            # Chỉ thêm sau EOF người dùng, không tính phần đệm vào duration_ms.
            for _ in range(15):
                if stopped.is_set() or audio.cancelled:
                    return
                socket.send(bytes(1600 * 4))
        except Exception as error:
            state["error"] = error

    try:
        if audio.cancelled:
            raise AudioInputError(CANCELLED)
        socket = _open_stream(url, auth)
        worker = Thread(target=send_audio, name="saleai-stt-send", daemon=True)
        worker.start()
        messages = 0
        previous = ""
        while monotonic() < deadline:
            if audio.cancelled:
                raise AudioInputError(CANCELLED)
            error = state["error"]
            if error is not None:
                if isinstance(error, AudioInputError):
                    raise error
                raise AIUnavailable(UNAVAILABLE)
            try:
                raw = socket.recv(timeout=min(0.1, max(0.001, deadline - monotonic())))
            except TimeoutError:
                continue
            messages += 1
            if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_RESPONSE or messages > 1024:
                raise AIUnavailable(BAD_RESPONSE)
            message = json.loads(raw)
            if not isinstance(message, dict):
                raise AIUnavailable(BAD_RESPONSE)
            kind = message.get("type")
            if kind == "ready":
                if message.get("sampleRate") != RATE:
                    raise AIUnavailable(BAD_RESPONSE)
            elif kind in {"partial", "final"}:
                text = _text(message.get("text"))
                if audio.cancelled:
                    raise AudioInputError(CANCELLED)
                if kind == "final":
                    if not state["samples"]:
                        raise AIUnavailable(BAD_RESPONSE)
                    if not text:
                        raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
                    return TranscribeResponse(
                        transcript=text, duration_ms=round(state["samples"] * 1000 / RATE),
                    )
                if text and text != previous:
                    partial(text)
                    previous = text
            elif kind == "error":
                raise AIUnavailable(UNAVAILABLE)
        raise AIUnavailable("Dịch vụ nhận giọng nói phản hồi quá lâu; hãy thử lại.")
    except (AudioInputError, AIUnavailable, ServiceBusy):
        raise
    except Exception:
        raise AIUnavailable(UNAVAILABLE) from None
    finally:
        stopped.set()
        audio.finish(cancel=True)
        if socket is not None:
            try:
                socket.close()
            except Exception:
                pass
        if worker is not None:
            worker.join(timeout=2)
