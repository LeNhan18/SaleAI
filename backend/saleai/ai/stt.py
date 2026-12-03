"""Giọng nói chỉ ở RAM; không ghi/log audio hoặc transcript."""

from __future__ import annotations

from io import BytesIO
from threading import BoundedSemaphore, Lock

from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.config import Settings
from saleai.core.transcript import normalize_transcript
from saleai.schemas.shop import TranscribeResponse
from saleai.services.intent import DEMO_TEXT

MAX_BYTES = 10 * 1024 * 1024
MAX_SECONDS = 60
_slots: dict[int, BoundedSemaphore] = {}
_slots_lock = Lock()
BUSY_MESSAGE = "Máy đang nhận giọng nói của nhiều người, bạn thử lại sau vài giây hoặc gõ yêu cầu nhé."


def _slot(config: Settings) -> BoundedSemaphore:
    size = max(1, config.stt_max_concurrent)
    with _slots_lock:
        return _slots.setdefault(size, BoundedSemaphore(size))


def _duration(audio: bytes) -> float:
    """Đếm frame thực tế trước khi chạy model, dừng ngay khi vượt 60 giây."""
    import av

    duration = 0.0
    with av.open(BytesIO(audio)) as container:
        for frame in container.decode(audio=0):
            if not frame.sample_rate:
                raise AudioInputError("Không đọc được âm thanh.")
            duration += frame.samples / frame.sample_rate
            if duration > MAX_SECONDS:
                raise AudioInputError("Âm thanh tối đa 60 giây.")
    if duration <= 0:
        raise AudioInputError("Âm thanh không có nội dung.")
    return duration


def transcribe(audio: bytes, content_type: str, config: Settings) -> TranscribeResponse:
    if not audio or len(audio) > MAX_BYTES:
        raise AudioInputError("Âm thanh phải có nội dung và không quá 10MB.")
    mime = content_type.split(";")[0].strip().lower()
    allowed = {
        "audio/webm": audio.startswith(b"\x1aE\xdf\xa3"),
        "audio/ogg": audio.startswith(b"OggS"),
        "audio/wav": audio.startswith(b"RIFF") and audio[8:12] == b"WAVE",
        "audio/x-wav": audio.startswith(b"RIFF") and audio[8:12] == b"WAVE",
        "audio/mp4": audio[4:8] == b"ftyp",
        "audio/m4a": audio[4:8] == b"ftyp",
        "audio/x-m4a": audio[4:8] == b"ftyp",
    }
    if not allowed.get(mime):
        raise AudioInputError("Chỉ nhận âm thanh webm, ogg, wav hoặc m4a hợp lệ.")
    if config.ai_mode == "mock":
        if not config.demo_mode:
            raise AudioInputError("Chế độ thử không nhận giọng nói, hãy gõ yêu cầu.")
        return TranscribeResponse(transcript=DEMO_TEXT, duration_ms=3400)
    slot = _slot(config)
    if not slot.acquire(blocking=False):
        raise ServiceBusy(BUSY_MESSAGE)
    buffer = None
    try:
        if config.stt_stream_provider not in {"zipformer", "remote"}:
            raise AIUnavailable("Cấu hình nhận dạng giọng nói chưa hợp lệ.")
        from saleai.ai.stt_stream import BufferedAudioBuffer

        media_format = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav"}.get(
            mime, "mp4",
        )
        buffer = BufferedAudioBuffer(audio)
        if config.stt_stream_provider == "remote":
            from saleai.ai.stt_remote import transcribe_remote

            result = transcribe_remote(buffer, media_format, config)
        else:
            duration = _duration(audio)
            from saleai.ai.stt_zipformer import recognize_zipformer

            result = recognize_zipformer(
                buffer, media_format, config.zipformer_model_dir, lambda text: None, stop_on_endpoint=False,
            ).model_copy(update={"duration_ms": round(duration * 1000)})
        transcript = normalize_transcript(result.transcript)
        if not transcript:
            raise AudioInputError("Chưa nghe rõ lời nói; bạn thử lại nhé.")
        return TranscribeResponse(transcript=transcript, duration_ms=result.duration_ms)
    except (AudioInputError, AIUnavailable, ServiceBusy):
        raise
    except ImportError:
        raise AIUnavailable("Chưa cài bộ nhận giọng nói; hãy gõ yêu cầu.") from None
    except Exception:
        raise AIUnavailable("Chưa đọc được âm thanh; hãy thử lại hoặc gõ yêu cầu.") from None
    finally:
        if buffer is not None:
            buffer.finish(cancel=True)
        slot.release()
