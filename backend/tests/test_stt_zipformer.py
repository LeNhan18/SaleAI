import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from saleai.ai import stt_stream, stt_zipformer
from saleai.ai.errors import AIUnavailable
from saleai.config import settings


def test_zipformer_partial_is_emitted_once_and_endpoint_closes_decoder(monkeypatch):
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(zeros=lambda *args, **kwargs: [], float32=None))
    closed = []

    def pcm_blocks(audio, media_format, size):
        assert media_format == "webm" and size == 1600
        try:
            yield from [[0] * size] * 4
        finally:
            closed.append(True)

    recognizer = Mock()
    recognizer.is_ready.return_value = False
    recognizer.is_endpoint.side_effect = [False, False, True]
    recognizer.get_result.side_effect = ["áo", "áo", "áo trắng", "áo trắng"]
    monkeypatch.setattr(stt_zipformer, "pcm_blocks", pcm_blocks)
    monkeypatch.setattr(stt_zipformer, "_load_recognizer", lambda directory: recognizer)
    config = replace(settings, stt_stream_provider="zipformer", zipformer_model_dir="synthetic")

    partial = []
    output = stt_stream.recognize(stt_stream.AudioBuffer(), "webm", config, partial.append)
    assert partial == ["áo", "áo trắng"]
    assert output.transcript == "áo trắng" and output.duration_ms == 300
    assert closed == [True]
    recognizer.create_stream.return_value.input_finished.assert_called_once_with()


def test_invalid_speech_provider_returns_safe_error():
    config = replace(settings, stt_stream_provider="invalid")
    with pytest.raises(AIUnavailable, match="Cấu hình nhận dạng giọng nói chưa hợp lệ"):
        stt_stream.recognize(stt_stream.AudioBuffer(), "webm", config, Mock())
