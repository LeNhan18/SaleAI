import sys
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from saleai.ai import stt, stt_stream
from saleai.ai.errors import AudioInputError


def test_audio_buffer_reads_in_order_and_cancellation_discards_pending_bytes(monkeypatch):
    audio = stt_stream.AudioBuffer()
    audio.feed(b"abcd")
    audio.feed(b"ef")
    assert audio.read(2) == b"ab" and audio.read(9) == b"cd"
    audio.finish()
    assert audio.read(9) == b"ef" and audio.read(9) == b""
    cancelled = stt_stream.AudioBuffer()
    cancelled.feed(b"synthetic")
    cancelled.finish(cancel=True)
    assert cancelled.cancelled and cancelled.read(9) == b""
    monkeypatch.setattr(stt, "MAX_BYTES", 3)
    limited = stt_stream.AudioBuffer()
    limited.feed(b"abc")
    with pytest.raises(AudioInputError):
        limited.feed(b"d")


def stub_decoder(monkeypatch, lengths):
    state = {"closed": False, "flush": False}

    class PCM(list):
        def reshape(self, *args):
            return self

    class Resampler:
        def __init__(self, **kwargs):
            assert kwargs["rate"] == stt_stream.RATE and kwargs["layout"] == "mono"

        def resample(self, frame):
            if frame is None:
                state["flush"] = True
                return []
            return [SimpleNamespace(to_ndarray=lambda length=length: PCM([0] * length)) for length in lengths]

    @contextmanager
    def opened(audio, **kwargs):
        assert isinstance(audio, stt_stream.AudioBuffer) and kwargs["format"] == "webm"
        try:
            yield SimpleNamespace(decode=lambda **kwargs: iter([object()]))
        finally:
            state["closed"] = True

    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(AudioResampler=Resampler, open=opened))
    return state


def test_pcm_decoder_closes_without_emitting_more_samples_after_cancellation(monkeypatch):
    state = stub_decoder(monkeypatch, [1600, 1600])
    audio = stt_stream.AudioBuffer()
    blocks = stt_stream.pcm_blocks(audio, "webm", 1600)
    assert len(next(blocks)) == 1600
    audio.finish(cancel=True)
    assert list(blocks) == []
    assert state == {"closed": True, "flush": False}


def test_pcm_decoder_duration_limit_is_inclusive_and_closes_after_overflow(monkeypatch):
    monkeypatch.setattr(stt, "MAX_SECONDS", 1)
    state = stub_decoder(monkeypatch, [16000])
    assert [len(block) for block in stt_stream.pcm_blocks(stt_stream.AudioBuffer(), "webm", 1600)] == [16000]
    assert state == {"closed": True, "flush": True}
    state = stub_decoder(monkeypatch, [16000, 1])
    with pytest.raises(AudioInputError, match="60"):
        list(stt_stream.pcm_blocks(stt_stream.AudioBuffer(), "webm", 1600))
    assert state == {"closed": True, "flush": False}


def test_buffered_post_audio_is_seekable_and_cancellation_closes_memory():
    audio = stt_stream.BufferedAudioBuffer(b"synthetic-mp4")
    assert audio.seekable() and audio.tell() == 0
    assert audio.read(3) == b"syn" and audio.tell() == 3
    assert audio.seek(-3, 2) == 10 and audio.read() == b"mp4"
    assert audio.seek(0) == 0 and audio.read() == b"synthetic-mp4"
    audio.finish(cancel=True)
    assert audio.cancelled and audio.read() == b"" and audio._source.closed
