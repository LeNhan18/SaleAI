"""Giải mã một luồng MediaRecorder liên tục và nhận dạng từng đoạn lời nói."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from threading import Condition
from typing import Any

from saleai.ai import stt
from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.config import Settings
from saleai.schemas.shop import TranscribeResponse

RATE = 16_000
BLOCK = 8_192  # 512 ms, một bội số của cửa sổ Silero


class AudioBuffer:
    """Đầu đọc tuần tự cho PyAV. Hai đầu dùng chung bộ nhớ, không dùng file tạm."""

    def __init__(self) -> None:
        self._ready = Condition()
        self._chunks: deque[bytes] = deque()
        self._eof = False
        self._cancelled = False
        self._received = 0

    def feed(self, chunk: bytes) -> None:
        with self._ready:
            self._received += len(chunk)
            if self._received > stt.MAX_BYTES:
                raise AudioInputError("Âm thanh không quá 10MB.")
            if not self._eof:
                self._chunks.append(chunk)
                self._ready.notify()

    def finish(self, *, cancel: bool = False) -> None:
        with self._ready:
            self._eof = True
            if cancel:
                self._cancelled = True
                self._chunks.clear()
            self._ready.notify_all()

    @property
    def cancelled(self) -> bool:
        with self._ready:
            return self._cancelled

    def read(self, size: int) -> bytes:
        with self._ready:
            self._ready.wait_for(lambda: self._chunks or self._eof)
            if not self._chunks:
                return b""
            chunk = self._chunks.popleft()
            if len(chunk) > size:
                chunk, rest = chunk[:size], chunk[size:]
                self._chunks.appendleft(rest)
            return chunk


def recognize(
    audio: AudioBuffer, media_format: str, config: Settings, partial: Callable[[str], None],
) -> TranscribeResponse:
    slot = stt._slot(config)
    if not slot.acquire(blocking=False):
        raise ServiceBusy(stt.BUSY_MESSAGE)
    try:
        import av
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps

        resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE, frame_size=BLOCK)
        chunks: list[Any] = []
        phrases = []
        previous = None
        quiet = 0
        samples = 0

        def transcribe_segment() -> None:
            if not chunks or audio.cancelled:
                return
            segments, _ = stt._model(config).transcribe(
                np.concatenate(chunks), language="vi", beam_size=1, condition_on_previous_text=False,
            )
            chunks.clear()
            text = " ".join(segment.text.strip() for segment in segments).strip()
            if text:
                phrases.append(text)
                partial(" ".join(phrases))

        def process(block: Any) -> bool:
            nonlocal previous, quiet
            speech = bool(get_speech_timestamps(block, min_speech_duration_ms=110, min_silence_duration_ms=80))
            if speech:
                if not chunks and previous is not None:
                    chunks.append(previous)
                chunks.append(block)
                quiet = 0
            else:
                quiet += len(block)
                if chunks:
                    chunks.append(block)
                    if quiet >= BLOCK:
                        transcribe_segment()
            previous = block
            return bool(phrases) and quiet >= 2 * BLOCK

        # Input không seek được. Khai báo container từ header MediaRecorder; mỗi packet chỉ giải mã một lần.
        with av.open(audio, format=media_format, buffer_size=4096) as container:
            for frame in container.decode(audio=0):
                if audio.cancelled:
                    break
                for wave in resampler.resample(frame):
                    pending = wave.to_ndarray().reshape(-1)
                    samples += len(pending)
                    if samples > stt.MAX_SECONDS * RATE:
                        raise AudioInputError("Âm thanh tối đa 60 giây.")
                    if process(pending):
                        return TranscribeResponse(transcript=" ".join(phrases), duration_ms=round(samples / 16))
            for wave in resampler.resample(None):
                pending = wave.to_ndarray().reshape(-1)
                samples += len(pending)
                if samples > stt.MAX_SECONDS * RATE:
                    raise AudioInputError("Âm thanh tối đa 60 giây.")
                if chunks:
                    chunks.append(pending)
                else:
                    process(pending)
        transcribe_segment()
        if not phrases:
            raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
        return TranscribeResponse(transcript=" ".join(phrases), duration_ms=round(samples / 16))
    except AudioInputError:
        raise
    except ImportError:
        raise AIUnavailable("Chưa cài bộ nhận giọng nói; hãy gõ yêu cầu.") from None
    except Exception:
        raise AIUnavailable("Chưa đọc được âm thanh; hãy thử lại hoặc gõ yêu cầu.") from None
    finally:
        slot.release()
