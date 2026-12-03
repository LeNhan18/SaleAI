import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from saleai.ai import stt_stream, stt_zipformer
from saleai.ai.errors import AIUnavailable, AudioInputError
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


def test_buffered_zipformer_reads_all_phrases_after_first_endpoint(monkeypatch):
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(zeros=lambda *args, **kwargs: [], float32=None))
    closed = []

    def blocks(*args):
        try:
            yield from [[0] * 1600] * 4
        finally:
            closed.append(True)

    recognizer = Mock()
    recognizer.is_ready.return_value = False
    recognizer.is_endpoint.return_value = True
    recognizer.get_result.side_effect = ["áo", "áo trắng", "áo trắng và", "áo trắng và quần", "áo trắng và quần"]
    monkeypatch.setattr(stt_zipformer, "pcm_blocks", blocks)
    monkeypatch.setattr(stt_zipformer, "_load_recognizer", lambda directory: recognizer)
    partials = []
    result = stt_zipformer.recognize_zipformer(
        stt_stream.BufferedAudioBuffer(b"synthetic"), "mp4", "synthetic", partials.append, stop_on_endpoint=False,
    )
    assert result.transcript == "áo trắng và quần" and result.duration_ms == 400
    assert partials == ["áo", "áo trắng", "áo trắng và", "áo trắng và quần"] and closed == [True]
    recognizer.is_endpoint.assert_not_called()


@pytest.mark.parametrize("cancel_at", ["before_load", "loading", "decode", "result", "partial", "final"])
def test_zipformer_cancellation_never_emits_a_final_result_and_closes_decoder(monkeypatch, cancel_at):
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(zeros=lambda *args, **kwargs: [], float32=None))
    audio = stt_stream.AudioBuffer()
    closed, partials = [], []
    recognizer = Mock()

    def load(directory):
        if cancel_at == "loading":
            audio.finish(cancel=True)
        return recognizer

    def blocks(*args):
        try:
            yield [0] * 1600
        finally:
            closed.append(True)

    def decode(stream):
        if cancel_at == "decode":
            audio.finish(cancel=True)

    results = [0]

    def result(stream):
        results[0] += 1
        if cancel_at == "result" or cancel_at == "final" and results[0] == 2:
            audio.finish(cancel=True)
        return "synthetic"

    def partial(text):
        partials.append(text)
        if cancel_at == "partial":
            audio.finish(cancel=True)

    recognizer.is_ready.side_effect = [True, False, False]
    recognizer.decode_stream.side_effect = decode
    recognizer.get_result.side_effect = result
    recognizer.is_endpoint.return_value = False
    monkeypatch.setattr(stt_zipformer, "_load_recognizer", load)
    monkeypatch.setattr(stt_zipformer, "pcm_blocks", blocks)
    if cancel_at == "before_load":
        audio.finish(cancel=True)
    with pytest.raises(AudioInputError):
        stt_zipformer.recognize_zipformer(audio, "webm", "synthetic", partial)
    assert closed == ([] if cancel_at in {"before_load", "loading"} else [True])
    if cancel_at in {"before_load", "loading", "decode", "result"}:
        assert partials == []


def test_zipformer_loads_only_local_weights_once(monkeypatch, tmp_path):
    weights = tmp_path / "streaming" / "int8"
    weights.mkdir(parents=True)
    for name in ["encoder", "decoder", "joiner"]:
        (weights / (name + ".int8.onnx")).write_bytes(b"synthetic-weight")
    (tmp_path / "tokens.txt").write_text("synthetic", encoding="utf-8")
    factory = Mock(return_value=object())
    monkeypatch.setitem(sys.modules, "sherpa_onnx", SimpleNamespace(
        OnlineRecognizer=SimpleNamespace(from_transducer=factory),
    ))
    stt_zipformer._load_recognizer.cache_clear()
    try:
        first = stt_zipformer._load_recognizer(str(tmp_path))
        assert stt_zipformer._load_recognizer(str(tmp_path)) is first
        factory.assert_called_once()
        options = factory.call_args.kwargs
        assert options["num_threads"] == 2 and options["sample_rate"] == 16000
        assert all(str(tmp_path) in options[name] for name in ["encoder", "decoder", "joiner", "tokens"])
    finally:
        stt_zipformer._load_recognizer.cache_clear()


def test_missing_zipformer_weights_keep_safe_reason_and_do_not_overrelease_slots(monkeypatch):
    config = replace(settings, stt_stream_provider="zipformer", zipformer_model_dir="")
    monkeypatch.setitem(sys.modules, "numpy", SimpleNamespace(zeros=lambda *args, **kwargs: [], float32=None))
    for _ in range(3):
        with pytest.raises(AIUnavailable, match="Chưa cấu hình trọng số"):
            stt_stream.recognize(stt_stream.AudioBuffer(), "webm", config, Mock())


def test_old_whisper_provider_is_rejected_without_model_fallback():
    config = replace(settings, stt_stream_provider="whisper")
    with pytest.raises(AIUnavailable, match="Cấu hình nhận dạng giọng nói chưa hợp lệ"):
        stt_stream.recognize(stt_stream.AudioBuffer(), "webm", config, Mock())
