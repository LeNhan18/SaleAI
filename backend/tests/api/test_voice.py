from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from saleai.ai import stt
from saleai.ai.errors import AudioInputError
from saleai.config import settings
from saleai.main import create_app
from saleai.services.intent import DEMO_TEXT

WEBM = b"\x1aE\xdf\xa3" + b"demo"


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


def test_live_voice_stub_memory_language_and_duration(monkeypatch):
    calls = []

    class Model:
        def transcribe(self, audio, **kwargs):
            assert isinstance(audio, BytesIO) and audio.read() == WEBM
            calls.append(kwargs)
            return iter([SimpleNamespace(text=" Xin chào ")]), SimpleNamespace(duration=3.4)

    monkeypatch.setattr(stt, "_duration", lambda audio: 3.4)
    monkeypatch.setattr(stt, "_model", lambda config: Model())
    live = replace(settings, ai_mode="live")
    assert stt.transcribe(WEBM, "audio/webm", live).duration_ms == 3400
    assert calls == [{"language": "vi", "vad_filter": True}]

    def too_long(audio):
        raise AudioInputError("Âm thanh tối đa 60 giây.")

    monkeypatch.setattr(stt, "_duration", too_long)
    with pytest.raises(AudioInputError, match="60"):
        stt.transcribe(WEBM, "audio/webm", live)
    assert len(calls) == 1


def test_frame_duration_limit_and_lazy_model_once(monkeypatch):
    import sys
    from contextlib import nullcontext

    frames = [SimpleNamespace(samples=48000, sample_rate=48000)] * 60
    container = SimpleNamespace(decode=lambda **kwargs: iter(frames))
    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(open=lambda source: nullcontext(container)))
    assert stt._duration(WEBM) == 60
    frames.append(SimpleNamespace(samples=1, sample_rate=48000))
    with pytest.raises(AudioInputError, match="60"):
        stt._duration(WEBM)
    loaded = []

    class FakeModel:
        def __init__(self, name, device):
            loaded.append((name, device))

    monkeypatch.setattr(stt, "_models", {})
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    assert stt._model(settings) is stt._model(settings)
    assert loaded == [(settings.whisper_model, settings.whisper_device)]


def test_concurrency_limit_returns_busy_503_and_releases(monkeypatch, tmp_path):
    from saleai.ai.errors import ServiceBusy

    live = replace(settings, ai_mode="live", stt_max_concurrent=2, db_path=tmp_path / "busy.db")
    slot = stt._slot(live)
    assert slot.acquire(blocking=False) and slot.acquire(blocking=False)
    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            # Giả lập lượt đầu đang giữ khóa để nạp Whisper.
            with stt._model_lock:
                pending = executor.submit(stt.transcribe, WEBM, "audio/webm", live)
                with pytest.raises(ServiceBusy):
                    pending.result(timeout=2)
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
