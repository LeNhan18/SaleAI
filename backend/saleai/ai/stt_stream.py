"""Giải mã một luồng MediaRecorder liên tục và nhận dạng từng đoạn lời nói."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Generator
from io import BytesIO
from threading import Condition
from typing import Any

from saleai.ai import stt
from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.config import Settings
from saleai.core.transcript import normalize_transcript
from saleai.schemas.shop import TranscribeResponse

RATE = 16_000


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


class BufferedAudioBuffer(AudioBuffer):
    """Tệp POST đã nhận đủ: giữ seek/tell trong RAM cho MP4/M4A có moov ở cuối."""

    def __init__(self, data: bytes) -> None:
        super().__init__()
        self._source = BytesIO(data)
        self.finish()

    def read(self, size: int = -1) -> bytes:
        with self._ready:
            return b"" if self._cancelled else self._source.read(size)

    def seek(self, offset: int, whence: int = 0) -> int:
        with self._ready:
            return self._source.seek(offset, whence)

    def tell(self) -> int:
        with self._ready:
            return self._source.tell()

    def seekable(self) -> bool:
        return True

    def finish(self, *, cancel: bool = False) -> None:
        super().finish(cancel=cancel)
        if cancel:
            with self._ready:
                self._source.close()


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
                if audio.cancelled:
                    return
                pcm = wave.to_ndarray().reshape(-1)
                samples += len(pcm)
                if samples > stt.MAX_SECONDS * RATE:
                    raise AudioInputError("Âm thanh tối đa 60 giây.")
                yield pcm
        if audio.cancelled:
            return
        for wave in resampler.resample(None):
            if audio.cancelled:
                return
            pcm = wave.to_ndarray().reshape(-1)
            samples += len(pcm)
            if samples > stt.MAX_SECONDS * RATE:
                raise AudioInputError("Âm thanh tối đa 60 giây.")
            yield pcm


def recognize(
    audio: AudioBuffer, media_format: str, config: Settings, partial: Callable[[str], None],
) -> TranscribeResponse:
    slot = stt._slot(config)
    if not slot.acquire(blocking=False):
        raise ServiceBusy(stt.BUSY_MESSAGE)

    def emit(text: str) -> None:
        partial(normalize_transcript(text))

    try:
        if config.stt_stream_provider == "remote":
            from saleai.ai.stt_remote import recognize_remote

            result = recognize_remote(audio, media_format, config, emit)
        elif config.stt_stream_provider == "zipformer":
            from saleai.ai.stt_zipformer import recognize_zipformer

            result = recognize_zipformer(audio, media_format, config.zipformer_model_dir, emit)
        else:
            raise AIUnavailable("Cấu hình nhận dạng giọng nói chưa hợp lệ.")
        return result.model_copy(update={"transcript": normalize_transcript(result.transcript)})
    except (AudioInputError, AIUnavailable, ServiceBusy):
        raise
    except ImportError:
        raise AIUnavailable("Chưa cài bộ nhận giọng nói; hãy gõ yêu cầu.") from None
    except Exception:
        raise AIUnavailable("Chưa đọc được âm thanh; hãy thử lại hoặc gõ yêu cầu.") from None
    finally:
        slot.release()
