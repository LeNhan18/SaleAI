"""Local speech model comparison. Run this server in a separate model environment."""

from __future__ import annotations

import argparse
import json
import sys
import wave
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import perf_counter, sleep

import numpy as np
import sherpa_onnx
from faster_whisper import WhisperModel

RATE = 16000
MAX_SAMPLES = 30 * RATE
ASSETS = Path(__file__).parent
Emit = Callable[..., None]


def read_wav(data: bytes) -> np.ndarray:
    with wave.open(BytesIO(data), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
            raise ValueError("Cần WAV PCM 16-bit, mono, 16 kHz.")
        if not 0 < wav.getnframes() <= MAX_SAMPLES:
            raise ValueError("Âm thanh phải dài hơn 0 và tối đa 30 giây.")
        frames = wav.readframes(wav.getnframes())
        if len(frames) != wav.getnframes() * 2:
            raise ValueError("Tệp WAV bị thiếu dữ liệu.")
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768


class Models:
    def __init__(self, zip_dir: Path, whisper: str) -> None:
        self.zip_dir = zip_dir
        self.whisper_name = whisper
        self.zip = None
        self.whisper = None
        self.lock = Lock()

    def zipformer(self, audio: np.ndarray, emit: Emit, paced: bool) -> None:
        if self.zip is None:
            files = self.zip_dir / "streaming" / "int8"
            self.zip = sherpa_onnx.OnlineRecognizer.from_transducer(
                tokens=str(self.zip_dir / "tokens.txt"),
                encoder=str(files / "encoder.int8.onnx"),
                decoder=str(files / "decoder.int8.onnx"),
                joiner=str(files / "joiner.int8.onnx"),
                num_threads=2, sample_rate=RATE, feature_dim=80,
                decoding_method="modified_beam_search", max_active_paths=4,
            )
        stream = self.zip.create_stream()
        started = perf_counter()
        compute = 0.0
        first = None
        previous = ""
        for offset in range(0, len(audio), RATE // 10):
            chunk = audio[offset:offset + RATE // 10]
            position = (offset + len(chunk)) / RATE
            if paced:
                sleep(max(0, started + position - perf_counter()))
            step = perf_counter()
            stream.accept_waveform(RATE, chunk)
            while self.zip.is_ready(stream):
                self.zip.decode_stream(stream)
            partial = self.zip.get_result(stream).strip()
            compute += perf_counter() - step
            if partial and partial != previous:
                first = position if first is None else first
                previous = partial
                emit("partial", "zipformer", text=partial, audio_seconds=round(position, 2))
        step = perf_counter()
        stream.accept_waveform(RATE, np.zeros(int(0.66 * RATE), dtype=np.float32))
        stream.input_finished()
        while self.zip.is_ready(stream):
            self.zip.decode_stream(stream)
        transcript = self.zip.get_result(stream).strip()
        tail = perf_counter() - step
        emit("result", "zipformer", text=transcript, compute_ms=round((compute + tail) * 1000),
             final_ms=round(tail * 1000), first_seconds=first)

    def faster_whisper(self, audio: np.ndarray, emit: Emit, _paced: bool) -> None:
        if self.whisper is None:
            self.whisper = WhisperModel(self.whisper_name, device="cpu", compute_type="int8",
                                        cpu_threads=2, local_files_only=True)
        started = perf_counter()
        segments, _ = self.whisper.transcribe(audio, language="vi", beam_size=5, vad_filter=True)
        transcript = " ".join(segment.text.strip() for segment in segments).strip()
        elapsed = round((perf_counter() - started) * 1000)
        emit("result", "whisper", text=transcript, compute_ms=elapsed, final_ms=elapsed, first_seconds=None)


class DemoServer(ThreadingHTTPServer):
    def __init__(self, port: int, models: Models, samples: Path | None) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.models = models
        self.samples = samples

    def handle_error(self, request, client_address) -> None:
        # Do not write speech input or recognizer output to logs.
        return


class Handler(BaseHTTPRequestHandler):
    server: DemoServer

    def setup(self) -> None:
        self.request.settimeout(15)
        super().setup()

    def log_message(self, format, *args) -> None:
        return

    def reply(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def error(self, status: int, message: str) -> None:
        self.reply(status, "application/json", json.dumps({"error": message}).encode())

    def allowed(self) -> bool:
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in hosts or (origin is not None and origin != f"http://{host}"):
            self.error(403, "Chỉ dùng trên máy này.")
            return False
        return True

    def do_GET(self) -> None:
        if not self.allowed():
            return
        assets = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            "/style.css": ("style.css", "text/css; charset=utf-8"),
        }
        if self.path in assets:
            name, content_type = assets[self.path]
            self.reply(200, content_type, (ASSETS / name).read_bytes())
            return
        if self.path == "/samples":
            names = [name for name in ("gtts-vi-0.wav", "gtts-vi-4.wav") if self.sample(name)]
            self.reply(200, "application/json", json.dumps(names).encode())
            return
        if self.path in {"/samples/gtts-vi-0.wav", "/samples/gtts-vi-4.wav"}:
            sample = self.sample(self.path.rsplit("/", 1)[1])
            if sample:
                self.reply(200, "audio/wav", sample.read_bytes())
                return
        self.error(404, "Không tìm thấy.")

    def sample(self, name: str) -> Path | None:
        path = self.server.samples / name if self.server.samples else None
        return path if path and path.is_file() and path.stat().st_size <= MAX_SAMPLES * 2 + 1024 else None

    def do_POST(self) -> None:
        if not self.allowed():
            return
        if self.path not in {"/compare", "/compare/fast"}:
            self.error(404, "Không tìm thấy.")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_SAMPLES * 2 + 1024:
            self.error(413, "Chọn âm thanh tối đa 30 giây.")
            return
        if self.headers.get("Content-Type") != "audio/wav":
            self.error(415, "Chỉ nhận WAV.")
            return
        models = self.server.models
        if not models.lock.acquire(blocking=False):
            self.error(409, "Đang xử lý lượt khác. Hãy thử lại khi đã xong.")
            return
        try:
            try:
                audio = read_wav(self.rfile.read(length))
            except (EOFError, OSError, ValueError, wave.Error):
                self.error(422, "Cần WAV PCM 16-bit, mono, 16 kHz và dài tối đa 30 giây.")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()

            def emit(kind: str, model: str, **fields) -> None:
                self.wfile.write((json.dumps(dict(kind=kind, model=model, **fields)) + "\n").encode())
                self.wfile.flush()

            for name, run in (("zipformer", models.zipformer), ("whisper", models.faster_whisper)):
                emit("start", name)
                try:
                    run(audio, emit, self.path == "/compare")
                except (BrokenPipeError, ConnectionResetError):
                    return
                except (OSError, ValueError, RuntimeError):
                    emit("error", name, text="Không chạy được model. Kiểm tra bộ trọng số và môi trường cài đặt.")
        finally:
            models.lock.release()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip-dir", type=Path, required=True)
    parser.add_argument("--whisper", default="turbo", help="Tên model đã có trong cache hoặc đường dẫn trọng số.")
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--port", type=int, default=8012)
    args = parser.parse_args()
    weights = args.zip_dir / "streaming" / "int8"
    if not (args.zip_dir / "tokens.txt").is_file() or not all(
        (weights / f"{name}.int8.onnx").is_file() for name in ("encoder", "decoder", "joiner")
    ):
        parser.error("--zip-dir phải trỏ đến thư mục chứa tokens.txt và streaming/int8.")
    with DemoServer(args.port, Models(args.zip_dir, args.whisper), args.samples) as server:
        sys.stdout.write(f"Speech Lab: http://127.0.0.1:{server.server_port}/\n")
        sys.stdout.flush()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
