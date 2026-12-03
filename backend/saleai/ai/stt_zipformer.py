"""Zipformer CPU dùng chung cho tệp trong RAM và luồng WebSocket."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

from saleai.ai.errors import AIUnavailable, AudioInputError
from saleai.ai.stt_stream import RATE, AudioBuffer, pcm_blocks
from saleai.schemas.shop import TranscribeResponse

_lock = Lock()


@lru_cache(maxsize=2)
def _load_recognizer(model_dir: str) -> Any:
    if not model_dir:
        raise AIUnavailable("Chưa cấu hình trọng số Zipformer trên máy chủ.")
    root = Path(model_dir)
    weights = root / "streaming" / "int8"
    files = {name: weights / f"{name}.int8.onnx" for name in ("encoder", "decoder", "joiner")}
    files["tokens"] = root / "tokens.txt"
    if not all(path.is_file() for path in files.values()):
        raise AIUnavailable("Thiếu tệp trọng số Zipformer trên máy chủ.")
    import sherpa_onnx

    return sherpa_onnx.OnlineRecognizer.from_transducer(
        **{name: str(path) for name, path in files.items()},
        num_threads=2, sample_rate=RATE, feature_dim=80,
        decoding_method="modified_beam_search", max_active_paths=4,
        enable_endpoint_detection=True, rule2_min_trailing_silence=0.9, rule3_min_utterance_length=60,
    )


def recognize_zipformer(
    audio: AudioBuffer, media_format: str, model_dir: str, partial: Callable[[str], None],
    *, stop_on_endpoint: bool = True,
) -> TranscribeResponse:
    import numpy as np

    with _lock:
        if audio.cancelled:
            raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
        recognizer = _load_recognizer(model_dir)
        if audio.cancelled:
            raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
        stream = recognizer.create_stream()

    def decode() -> str:
        while not audio.cancelled and recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
        return "" if audio.cancelled else recognizer.get_result(stream).strip()

    samples = 0
    previous = ""
    with closing(pcm_blocks(audio, media_format, RATE // 10)) as blocks:
        for block in blocks:
            if audio.cancelled:
                raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
            samples += len(block)
            with _lock:
                if audio.cancelled:
                    raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
                stream.accept_waveform(RATE, block)
                text = decode()
                endpoint = stop_on_endpoint and bool(text) and recognizer.is_endpoint(stream)
            if audio.cancelled:
                raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
            if text and text != previous:
                partial(text)
                previous = text
            if endpoint:
                break
    if not samples or audio.cancelled:
        raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
    with _lock:
        if audio.cancelled:
            raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
        stream.accept_waveform(RATE, np.zeros(int(0.66 * RATE), dtype=np.float32))
        stream.input_finished()
        final = decode()
    if not final or audio.cancelled:
        raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
    return TranscribeResponse(transcript=final, duration_ms=round(samples * 1_000 / RATE))
