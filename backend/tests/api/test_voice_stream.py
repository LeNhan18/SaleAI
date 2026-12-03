from dataclasses import replace
from threading import Event

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from saleai.ai import stt, stt_stream
from saleai.config import settings
from saleai.main import create_app
from saleai.schemas.shop import TranscribeResponse

PATH = "/shop/transcribe/stream"
WEBM = b"\x1aE\xdf\xa3"


def test_mock_stream_and_origin(client, tmp_path):
    with client.websocket_connect(PATH, headers={"Origin": "http://localhost:3000"}) as socket:
        frame = socket.receive_json()
        assert frame["type"] == "final" and frame["duration_ms"] == 3400 and frame["text"]
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PATH, headers={"Origin": "https://other.test"}):
        pass
    with (
        TestClient(create_app(replace(settings, db_path=tmp_path / "db", demo_mode=False))) as app,
        app.websocket_connect(PATH) as socket,
    ):
        assert socket.receive_json()["type"] == "error"


def test_live_partial_before_stop_then_final(monkeypatch, tmp_path):
    def recognize(audio, media_format, config, partial):
        assert media_format == "webm"
        assert audio.read(4) == WEBM
        assert audio.read(4) == b"next"
        partial("áo")
        assert audio.read(4) == b""
        return TranscribeResponse(transcript="áo trắng", duration_ms=950)

    monkeypatch.setattr(stt_stream, "recognize", recognize)
    with (
        TestClient(create_app(replace(settings, db_path=tmp_path / "db", ai_mode="live"))) as app,
        app.websocket_connect(PATH) as socket,
    ):
        socket.send_bytes(WEBM + b"next")
        assert socket.receive_json() == {"type": "partial", "text": "áo"}
        socket.send_json({"type": "stop"})
        assert socket.receive_json() == {"type": "final", "text": "áo trắng", "duration_ms": 950}
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()


def test_live_stream_limits_before_processing(monkeypatch, tmp_path):
    monkeypatch.setattr(stt, "MAX_BYTES", 5)
    monkeypatch.setattr(stt, "MAX_SECONDS", 0.05)
    with TestClient(create_app(replace(settings, db_path=tmp_path / "db", ai_mode="live"))) as app:
        with app.websocket_connect(PATH) as socket:
            socket.send_bytes(WEBM + b"extra")
            assert socket.receive_json() == {"type": "error", "detail": "Âm thanh không quá 10MB."}
        with app.websocket_connect(PATH) as socket:
            assert socket.receive_json() == {"type": "error", "detail": "Phiên nhận giọng nói tối đa 60 giây."}


def test_live_stream_finishes_without_stop_and_releases_session(monkeypatch, tmp_path):
    def recognize(audio, media_format, config, partial):
        assert media_format == "ogg" and audio.read(4) == b"OggS"
        partial("áo")
        return TranscribeResponse(transcript="áo", duration_ms=1250)

    monkeypatch.setattr(stt_stream, "recognize", recognize)
    config = replace(settings, db_path=tmp_path / "db", ai_mode="live", stt_max_concurrent=1)
    with TestClient(create_app(config)) as app:
        for _ in range(2):
            with app.websocket_connect(PATH) as socket:
                socket.send_bytes(b"OggS")
                assert socket.receive_json()["type"] == "partial"
                assert socket.receive_json() == {"type": "final", "text": "áo", "duration_ms": 1250}
                with pytest.raises(WebSocketDisconnect):
                    socket.receive_json()


def test_disconnect_after_stop_releases_session_during_recognition(monkeypatch, tmp_path):
    received_eof = Event()
    release_recognition = Event()
    first_buffer = []

    def recognize(audio, media_format, config, partial):
        assert audio.read(4) == WEBM
        if not first_buffer:
            first_buffer.append(audio)
            assert audio.read(4) == b""
            received_eof.set()
            release_recognition.wait(5)
        return TranscribeResponse(transcript="áo", duration_ms=950)

    monkeypatch.setattr(stt_stream, "recognize", recognize)
    config = replace(settings, db_path=tmp_path / "db", ai_mode="live", stt_max_concurrent=1)
    with TestClient(create_app(config)) as app:
        try:
            with app.websocket_connect(PATH) as socket:
                socket.send_bytes(WEBM)
                socket.send_json({"type": "stop"})
                assert received_eof.wait(2)
                socket.close()
            with app.websocket_connect(PATH) as socket:
                socket.send_bytes(WEBM)
                assert socket.receive_json() == {"type": "final", "text": "áo", "duration_ms": 950}
                assert first_buffer[0].cancelled
        finally:
            release_recognition.set()


def test_stream_rejects_audio_after_stop(monkeypatch, tmp_path):
    release_recognition = Event()

    def recognize(audio, media_format, config, partial):
        release_recognition.wait(5)
        return TranscribeResponse(transcript="áo", duration_ms=950)

    monkeypatch.setattr(stt_stream, "recognize", recognize)
    config = replace(settings, db_path=tmp_path / "db", ai_mode="live")
    with TestClient(create_app(config)) as app:
        try:
            with app.websocket_connect(PATH) as socket:
                socket.send_bytes(WEBM)
                socket.send_json({"type": "stop"})
                socket.send_json({"type": "stop"})
                socket.send_bytes(b"extra")
                assert socket.receive_json() == {"type": "error", "detail": "Đã dừng nhận âm thanh cho lượt này."}
        finally:
            release_recognition.set()
