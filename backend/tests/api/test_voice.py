from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from saleai.ai import stt, stt_zipformer
from saleai.ai.errors import AudioInputError
from saleai.config import settings
from saleai.main import create_app
from saleai.schemas.shop import TranscribeResponse
from saleai.services.intent import DEMO_TEXT

WEBM = b"\x1aE\xdf\xa3" + b"demo"


@pytest.mark.parametrize("provider", ["zipformer", "remote"])
def test_final_spelling_cleanup_preserves_amount_size_and_negation(monkeypatch, provider):
    from saleai.ai import stt_remote

    def recognize(*args, **kwargs):
        return TranscribeResponse(transcript=" không lấy áo xơ mi size XL trên 459.000đ ", duration_ms=1000)

    monkeypatch.setattr(stt, "_duration", lambda audio: 1)
    monkeypatch.setattr(stt_zipformer, "recognize_zipformer", recognize)
    monkeypatch.setattr(stt_remote, "transcribe_remote", recognize)
    result = stt.transcribe(WEBM, "audio/webm", replace(settings, ai_mode="live", stt_stream_provider=provider))
    assert result.transcript == "không lấy áo sơ mi size XL trên 459.000đ"
    assert result.duration_ms == 1000


def test_mock_voice_and_input_validation(client, tmp_path):
    result = client.post("/shop/transcribe", files={"audio": ("voice.webm", WEBM, "audio/webm")})
    assert result.status_code == 200
    assert result.json() == {"transcript": DEMO_TEXT, "duration_ms": 3400}
    assert client.post("/shop/transcribe", files={"audio": ("bad.txt", b"abc", "text/plain")}).status_code == 422
    assert client.post("/shop/transcribe", files={"wrong": ("voice.webm", WEBM, "audio/webm")}).status_code == 422
    assert client.post("/shop/transcribe", json={"audio": "bad"}).status_code == 422
    with TestClient(create_app(replace(settings, db_path=tmp_path / "other.db", demo_mode=False))) as disabled:
        response = disabled.post("/shop/transcribe", files={"audio": ("voice.webm", WEBM, "audio/webm")})
        assert response.status_code == 422
        assert response.json()["detail"] == "Chế độ thử không nhận giọng nói, hãy gõ yêu cầu."


def test_audio_never_rolls_to_disk_and_size_enforced(client, monkeypatch):
    import tempfile

    def forbidden(*args, **kwargs):
        raise AssertionError("Audio must not touch disk")

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", forbidden)
    large = WEBM + b"x" * (2 * 1024 * 1024)
    assert client.post("/shop/transcribe", files={"audio": ("voice.webm", large, "audio/webm")}).status_code == 200
    large = WEBM + b"x" * stt.MAX_BYTES
    assert client.post("/shop/transcribe", files={"audio": ("voice.webm", large, "audio/webm")}).status_code == 413
    large += b"x" * 65536
    assert client.post("/shop/transcribe", files={"audio": ("voice.webm", large, "audio/webm")}).status_code == 413


@pytest.mark.parametrize("payload,mime,media_format", [
    (WEBM, "audio/webm;codecs=opus", "webm"), (b"OggSsynthetic", "audio/ogg", "ogg"),
    (b"RIFF0000WAVEsynthetic", "audio/wav", "wav"), (b"RIFF0000WAVEsynthetic", "audio/x-wav", "wav"),
    (b"0000ftypsynthetic", "audio/mp4", "mp4"), (b"0000ftypsynthetic", "audio/m4a", "mp4"),
    (b"0000ftypsynthetic", "audio/x-m4a", "mp4"),
])
def test_live_voice_uses_zipformer_full_buffer_and_full_input_duration(monkeypatch, payload, mime, media_format):
    calls = []
    buffers = []

    def recognize(audio, format, model_dir, partial, *, stop_on_endpoint):
        assert audio.read(stt.MAX_BYTES + 1) == payload and audio.read(1) == b""
        assert model_dir == "synthetic-model"
        buffers.append(audio)
        calls.append((format, stop_on_endpoint))
        return TranscribeResponse(transcript=" Xin chào đầy đủ ", duration_ms=100)

    monkeypatch.setattr(stt, "_duration", lambda audio: 3.4)
    monkeypatch.setattr(stt_zipformer, "recognize_zipformer", recognize)
    live = replace(settings, ai_mode="live", stt_stream_provider="zipformer", zipformer_model_dir="synthetic-model")
    result = stt.transcribe(payload, mime, live)
    assert result.duration_ms == 3400 and result.transcript == "Xin chào đầy đủ"
    assert calls == [(media_format, False)] and buffers[0].cancelled

    def too_long(audio):
        raise AudioInputError("Âm thanh tối đa 60 giây.")

    monkeypatch.setattr(stt, "_duration", too_long)
    with pytest.raises(AudioInputError, match="60"):
        stt.transcribe(payload, mime, live)
    assert len(calls) == 1


def test_frame_duration_limit_before_any_model_load(monkeypatch):
    import sys
    from contextlib import nullcontext

    frames = [SimpleNamespace(samples=48000, sample_rate=48000)] * 60
    container = SimpleNamespace(decode=lambda **kwargs: iter(frames))
    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(open=lambda source: nullcontext(container)))
    assert stt._duration(WEBM) == 60
    frames.append(SimpleNamespace(samples=1, sample_rate=48000))
    with pytest.raises(AudioInputError, match="60"):
        stt._duration(WEBM)


def test_remote_upload_is_exposed_through_existing_api(client, monkeypatch):
    from contextlib import asynccontextmanager

    import httpx

    from saleai.ai import stt_audio

    client.app.state.settings = replace(
        client.app.state.settings, ai_mode="live", stt_stream_provider="remote",
        stt_remote_base_url="https://stt.invalid",
    )
    monkeypatch.setattr(stt_audio, "wav_bytes", lambda *args: (b"synthetic-wav", 5400))

    @asynccontextmanager
    async def stream(*args, **kwargs):
        yield httpx.Response(200, stream=httpx.ByteStream(b'{"status":"success","text":"synthetic"}'))

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    response = client.post("/shop/transcribe", files={"audio": ("synthetic.webm", WEBM, "audio/webm")})
    assert response.status_code == 200
    assert response.json() == {"transcript": "synthetic", "duration_ms": 5400}

    @asynccontextmanager
    async def busy(*args, **kwargs):
        yield httpx.Response(503, stream=httpx.ByteStream(b'{"detail":"private-provider-message"}'))

    monkeypatch.setattr(httpx.AsyncClient, "stream", busy)
    for _ in range(3):
        response = client.post("/shop/transcribe", files={"audio": ("synthetic.webm", WEBM, "audio/webm")})
        assert response.status_code == 503 and response.json()["detail"] == stt.BUSY_MESSAGE


def test_concurrency_limit_returns_busy_503_and_releases(monkeypatch, tmp_path):
    from saleai.ai.errors import ServiceBusy

    live = replace(settings, ai_mode="live", stt_stream_provider="zipformer",
                   stt_max_concurrent=2, db_path=tmp_path / "busy.db")
    slot = stt._slot(live)
    assert slot.acquire(blocking=False) and slot.acquire(blocking=False)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            # Khi mọi slot bận, request bị từ chối ngay cả lúc khóa model đang được giữ.
            with stt_zipformer._lock:
                pending = executor.submit(stt.transcribe, WEBM, "audio/webm", live)
                with pytest.raises(ServiceBusy):
                    pending.result(timeout=2)
            assert not slot.acquire(blocking=False)
        with TestClient(create_app(live)) as client:
            response = client.post("/shop/transcribe", files={"audio": ("voice.webm", WEBM, "audio/webm")})
            assert response.status_code == 503
            assert response.json()["detail"] == stt.BUSY_MESSAGE
    finally:
        slot.release()
        slot.release()
    # Sau khi nhả chỗ, và sau một lượt lỗi, chỗ vẫn được trả lại.
    monkeypatch.setattr(stt, "_duration", lambda audio: 1 / 0)
    for _ in range(3):
        with pytest.raises(Exception, match="đọc được âm thanh"):
            stt.transcribe(WEBM, "audio/webm", live)
