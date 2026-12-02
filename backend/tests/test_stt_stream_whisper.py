import sys
from types import SimpleNamespace

import pytest

from saleai.ai import stt, stt_stream
from saleai.ai.errors import AudioInputError
from saleai.config import settings


@pytest.mark.parametrize("cancel", ["none", "segments", "loading", "transcribe"])
def test_whisper_closes_segments_and_stops_after_cancellation(monkeypatch, cancel):
    audio = stt_stream.AudioBuffer()
    closed = []
    decoded = []
    partials = []

    def segments():
        try:
            decoded.append(1)
            if cancel == "segments":
                audio.finish(cancel=True)
            yield SimpleNamespace(text=" áo ")
            decoded.append(2)
            yield SimpleNamespace(text=" trắng ")
        finally:
            closed.append(True)

    def blocks(*args):
        yield b"x" * stt_stream.BLOCK

    def model(config):
        if cancel == "loading":
            audio.finish(cancel=True)
        return SimpleNamespace(transcribe=transcribe)

    def transcribe(*args, **kwargs):
        if cancel == "transcribe":
            audio.finish(cancel=True)
        return segments(), None

    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(concatenate=lambda chunks: b"".join(chunks)))
    monkeypatch.setitem(
        sys.modules, "faster_whisper.vad", SimpleNamespace(get_speech_timestamps=lambda *args, **kwargs: [True]),
    )
    monkeypatch.setattr(stt_stream, "pcm_blocks", blocks)
    monkeypatch.setattr(stt, "_model", model)
    if cancel != "none":
        with pytest.raises(AudioInputError):
            stt_stream._whisper(audio, "webm", settings, partials.append)
        assert decoded == ([1] if cancel == "segments" else []) and partials == []
    else:
        result = stt_stream._whisper(audio, "webm", settings, partials.append)
        assert result.transcript == "áo trắng" and partials == ["áo trắng"]
        assert decoded == [1, 2]
    assert closed == ([] if cancel in {"loading", "transcribe"} else [True])
