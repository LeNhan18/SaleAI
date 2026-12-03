"""Chuyển audio cho STT từ xa trong RAM, không giữ metadata của bản ghi."""

from __future__ import annotations

import sys
import wave
from array import array
from collections.abc import Iterator
from io import BytesIO

from saleai.ai import stt
from saleai.ai.errors import AudioInputError
from saleai.ai.stt_stream import RATE, AudioBuffer


def pcm_bytes(audio: AudioBuffer, media_format: str, *, floating: bool) -> Iterator[bytes]:
    """Mono 16 kHz little-endian: float32 cho WS, int16 cho WAV."""
    import av

    width = 4 if floating else 2
    samples = 0
    resampler = av.AudioResampler(format="flt" if floating else "s16", layout="mono", rate=RATE, frame_size=1600)

    def blocks(frame) -> Iterator[bytes]:
        nonlocal samples
        for output in resampler.resample(frame):
            if audio.cancelled:
                raise AudioInputError("Đã dừng nhận âm thanh cho lượt này.")
            samples += output.samples
            if samples > stt.MAX_SECONDS * RATE:
                raise AudioInputError("Âm thanh tối đa 60 giây.")
            raw = bytes(output.planes[0])[:output.samples * width]
            if sys.byteorder != "little":
                values = array("f" if floating else "h")
                values.frombytes(raw)
                values.byteswap()
                raw = values.tobytes()
            yield raw

    if audio.cancelled:
        raise AudioInputError("Đã dừng nhận âm thanh cho lượt này.")
    try:
        with av.open(audio, format=media_format, buffer_size=4096) as container:
            for frame in container.decode(audio=0):
                if audio.cancelled:
                    raise AudioInputError("Đã dừng nhận âm thanh cho lượt này.")
                yield from blocks(frame)
            yield from blocks(None)
    except AudioInputError:
        raise
    except (av.error.FFmpegError, ValueError):
        raise AudioInputError("Không đọc được âm thanh; hãy ghi lại hoặc chọn tệp khác.") from None
    if not samples:
        raise AudioInputError("Âm thanh không có nội dung.")


def wav_bytes(audio: AudioBuffer, media_format: str) -> tuple[bytes, int]:
    output = BytesIO()
    samples = 0
    with wave.open(output, "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(RATE)
        for block in pcm_bytes(audio, media_format, floating=False):
            samples += len(block) // 2
            target.writeframesraw(block)
    return output.getvalue(), round(samples * 1000 / RATE)
