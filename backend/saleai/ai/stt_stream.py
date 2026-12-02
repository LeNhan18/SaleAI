"""Giải mã một luồng MediaRecorder liên tục và nhận dạng từng đoạn lời nói."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Generator
from contextlib import closing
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


def pcm_blocks(audio: AudioBuffer, media_format: str, block_size: int) -> Generator[Any]:
    import av

    samples = 0
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE, frame_size=block_size)
    # MediaRecorder mở một container. Giữ decoder đó suốt phiên để mỗi packet chỉ đọc một lần.
    with av.open(audio, format=media_format, buffer_size=4096) as container:
        for frame in container.decode(audio=0):
            if audio.cancelled:
                return
            for wave in resampler.resample(frame):
                pcm = wave.to_ndarray().reshape(-1)
                samples += len(pcm)
                if samples > stt.MAX_SECONDS * RATE:
                    raise AudioInputError("Âm thanh tối đa 60 giây.")
                yield pcm
        for wave in resampler.resample(None):
            pcm = wave.to_ndarray().reshape(-1)
            samples += len(pcm)
            if samples > stt.MAX_SECONDS * RATE:
                raise AudioInputError("Âm thanh tối đa 60 giây.")
            yield pcm


def _whisper(
    audio: AudioBuffer, media_format: str, config: Settings, partial: Callable[[str], None],
) -> TranscribeResponse:
    import numpy as np
    from faster_whisper.vad import get_speech_timestamps

    chunks: list[Any] = []
    phrases = []
    previous = None
    quiet = 0
    samples = 0

    def transcribe_segment() -> None:
        if not chunks or audio.cancelled:
            return
        model = stt._model(config)
        if audio.cancelled:
            return
        segments, _ = model.transcribe(
            np.concatenate(chunks), language="vi", beam_size=1, condition_on_previous_text=False,
        )
        chunks.clear()
        parts = []
        with closing(segments):
            while not audio.cancelled:
                try:
                    segment = next(segments)
                except StopIteration:
                    break
                if audio.cancelled:
                    return
                parts.append(segment.text.strip())
        if audio.cancelled:
            return
        text = " ".join(parts).strip()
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

    with closing(pcm_blocks(audio, media_format, BLOCK)) as blocks:
        for pending in blocks:
            samples += len(pending)
            if chunks and len(pending) < BLOCK:
                chunks.append(pending)
            elif process(pending):
                break
    transcribe_segment()
    if not phrases:
        raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
    return TranscribeResponse(transcript=" ".join(phrases), duration_ms=round(samples / 16))


def recognize(
    audio: AudioBuffer, media_format: str, config: Settings, partial: Callable[[str], None],
) -> TranscribeResponse:
    slot = stt._slot(config)
    if not slot.acquire(blocking=False):
        raise ServiceBusy(stt.BUSY_MESSAGE)
    try:
        if config.stt_stream_provider == "zipformer":
            from saleai.ai.stt_zipformer import recognize_zipformer

            return recognize_zipformer(audio, media_format, config.zipformer_model_dir, partial)
        if config.stt_stream_provider != "whisper":
            raise AIUnavailable("Cấu hình nhận dạng giọng nói chưa hợp lệ.")
        return _whisper(audio, media_format, config, partial)
    except (AudioInputError, AIUnavailable):
        raise
    except ImportError:
        raise AIUnavailable("Chưa cài bộ nhận giọng nói; hãy gõ yêu cầu.") from None
    except Exception:
        raise AIUnavailable("Chưa đọc được âm thanh; hãy thử lại hoặc gõ yêu cầu.") from None
    finally:
        slot.release()
