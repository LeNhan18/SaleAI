"""Local speech model comparison. Run this server in a separate model environment."""

from __future__ import annotations

import argparse
import json
import secrets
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
UPLOAD_TIMEOUT = 10.0
ASSETS = Path(__file__).parent
Emit = Callable[..., None]
BUSY = "Đang xử lý lượt khác. Hãy thử lại khi đã xong."
MODEL_ERROR = "Không chạy được model. Kiểm tra bộ trọng số và môi trường cài đặt."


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


class ZipformerStream:
    def __init__(self, recognizer):
        self.recognizer = recognizer
        self.stream = recognizer.create_stream()
        self.samples = 0
        self.compute = 0.0
        self.first = None
        self.text = ""

    def decode(self) -> str:
        while self.recognizer.is_ready(self.stream):
            self.recognizer.decode_stream(self.stream)
        return self.recognizer.get_result(self.stream).strip()

    def accept(self, audio: np.ndarray) -> dict:
        self.samples += len(audio)
        started = perf_counter()
        self.stream.accept_waveform(RATE, audio)
        text = self.decode()
        self.compute += perf_counter() - started
        if not text or text == self.text:
            return {}
        self.text = text
        position = self.samples / RATE
        if self.first is None:
            self.first = position
        return {"text": text, "audio_seconds": round(position, 2)}

    def finish(self) -> dict:
        started = perf_counter()
        self.stream.accept_waveform(RATE, np.zeros(int(0.66 * RATE), dtype=np.float32))
        self.stream.input_finished()
        text = self.decode()
        tail = perf_counter() - started
        return {"text": text, "compute_ms": round((self.compute + tail) * 1000),
                "final_ms": round(tail * 1000), "first_seconds": self.first}


class Models:
    def __init__(self, zip_dir: Path, whisper: str) -> None:
        self.zip_dir = zip_dir
        self.whisper_name = whisper
        self.zip = None
        self.whisper = None
        self.lock = Lock()

    def open_zipformer(self) -> ZipformerStream:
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
        return ZipformerStream(self.zip)

    def zipformer(self, audio: np.ndarray, emit: Emit, paced: bool) -> None:
        stream = self.open_zipformer()
        started = perf_counter()
        for offset in range(0, len(audio), RATE // 10):
            chunk = audio[offset:offset + RATE // 10]
            position = (offset + len(chunk)) / RATE
            if paced:
                sleep(max(0, started + position - perf_counter()))
            if partial := stream.accept(chunk):
                emit("partial", "zipformer", **partial)
        emit("result", "zipformer", **stream.finish())

    def faster_whisper(self, audio: np.ndarray, emit: Emit, _paced: bool) -> None:
        if self.whisper is None:
            self.whisper = WhisperModel(self.whisper_name, device="cpu", compute_type="int8",
                                        cpu_threads=2, local_files_only=True)
        started = perf_counter()
        segments, _ = self.whisper.transcribe(audio, language="vi", beam_size=5, vad_filter=True)
        transcript = " ".join(segment.text.strip() for segment in segments).strip()
        elapsed = round((perf_counter() - started) * 1000)
        emit("result", "whisper", text=transcript, compute_ms=elapsed, final_ms=elapsed, first_seconds=None)


class LiveRecording:
    def __init__(self, stream: ZipformerStream) -> None:
        self.stream = stream
        self.token = secrets.token_urlsafe(24)
        self.pcm = bytearray()
        self.started = self.last_chunk = perf_counter()

    def expired(self) -> bool:
        now = perf_counter()
        return now - self.last_chunk >= 10 or now - self.started >= 60


class DemoServer(ThreadingHTTPServer):
    def __init__(self, port: int, models: Models, samples: Path | None) -> None:
        super().__init__(("127.0.0.1", port), Handler)
        self.models = models
        self.samples = samples
        self.live: LiveRecording | None = None

    def expire_recording(self) -> None:
        if self.live is not None and self.live.expired():
            self.live = None

    def service_actions(self) -> None:
        live = self.live
        if live is not None and live.expired() and self.models.lock.acquire(blocking=False):
            try:
                self.expire_recording()
            finally:
                self.models.lock.release()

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
            "/live.js": ("live.js", "text/javascript; charset=utf-8"),
            "/microphone.js": ("microphone.js", "text/javascript; charset=utf-8"),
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

    def read_body(self, length: int) -> bytes:
        deadline = perf_counter() + UPLOAD_TIMEOUT
        original_timeout = self.connection.gettimeout()
        data = bytearray()
        try:
            while len(data) < length:
                remaining = deadline - perf_counter()
                if remaining <= 0:
                    raise TimeoutError
                self.connection.settimeout(remaining)
                chunk = self.rfile.read1(min(length - len(data), 65536))
                if not chunk:
                    raise EOFError
                data.extend(chunk)
            return bytes(data)
        finally:
            self.connection.settimeout(original_timeout)

    def upload_timeout(self) -> None:
        self.close_connection = True
        self.error(408, "Tải âm thanh quá lâu; hãy thử lại.")

    def do_POST(self) -> None:
        if not self.allowed():
            return
        if self.path in {"/live/start", "/live/chunk", "/live/finish", "/live/cancel"}:
            self.live_request()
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
            self.error(409, BUSY)
            return
        try:
            self.server.expire_recording()
            if self.server.live is not None:
                self.error(409, BUSY)
                return
            try:
                audio = read_wav(self.read_body(length))
            except TimeoutError:
                self.upload_timeout()
                return
            except (EOFError, OSError, ValueError, wave.Error):
                self.error(422, "Cần WAV PCM 16-bit, mono, 16 kHz và dài tối đa 30 giây.")
                return
            self.start_results()
            self.run_model("zipformer", models.zipformer, audio, self.path == "/compare")
            self.run_model("whisper", models.faster_whisper, audio)
        finally:
            models.lock.release()

    def start_results(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def emit(self, kind: str, model: str, **fields) -> None:
        self.wfile.write((json.dumps(dict(kind=kind, model=model, **fields)) + "\n").encode())
        self.wfile.flush()

    def run_model(self, name: str, run, audio: np.ndarray, paced: bool = False) -> None:
        self.emit("start", name)
        try:
            run(audio, self.emit, paced)
        except (ConnectionError, TimeoutError):
            raise
        except (OSError, ValueError, RuntimeError):
            self.emit("error", name, text=MODEL_ERROR)

    def live_request(self) -> None:
        if self.headers.get("Content-Type") != "application/octet-stream":
            self.error(415, "Chỉ nhận PCM từ micro.")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        chunk = self.path == "/live/chunk"
        if (chunk and not (0 < length <= RATE * 2 and length % 2 == 0)) or (not chunk and length != 0):
            self.error(422, "Gói âm thanh không hợp lệ.")
            return
        try:
            pcm = self.read_body(length)
        except TimeoutError:
            self.upload_timeout()
            return
        except (EOFError, OSError):
            self.error(422, "Gói âm thanh bị thiếu.")
            return
        models = self.server.models
        if not models.lock.acquire(blocking=False):
            self.error(409, BUSY)
            return
        try:
            self.server.expire_recording()
            live = self.server.live
            if self.path == "/live/start":
                if live is not None:
                    self.error(409, BUSY)
                    return
                live = LiveRecording(models.open_zipformer())
                self.server.live = live
                self.reply(200, "application/json", json.dumps({"session": live.token}).encode())
                return
            if live is None or live.token != self.headers.get("X-Speech-Session"):
                self.error(410, "Phiên micro đã kết thúc. Hãy mở lại micro.")
                return
            if self.path == "/live/cancel":
                self.server.live = None
                self.reply(200, "application/json", b"{}")
                return
            if self.headers.get("X-Sample-Offset") != str(len(live.pcm) // 2):
                self.error(409, "Thứ tự gói âm thanh không khớp.")
                return
            if chunk:
                if len(live.pcm) + length > MAX_SAMPLES * 2:
                    self.server.live = None
                    self.error(413, "Chọn âm thanh tối đa 30 giây.")
                    return
                result = live.stream.accept(np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768)
                live.pcm.extend(pcm)
                live.last_chunk = perf_counter()
                self.reply(200, "application/json", json.dumps(result).encode())
                return

            self.server.live = None
            if not live.pcm:
                self.error(422, "Chưa nhận được âm thanh từ micro.")
                return
            audio = np.frombuffer(live.pcm, dtype="<i2").astype(np.float32) / 32768
            self.start_results()
            try:
                result = live.stream.finish()
            except (ValueError, RuntimeError, OSError):
                self.emit("error", "zipformer", text=MODEL_ERROR)
            else:
                self.emit("result", "zipformer", **result)
            self.run_model("whisper", models.faster_whisper, audio)
        except (ConnectionError, TimeoutError):
            return
        except (ValueError, RuntimeError, OSError):
            self.server.live = None
            self.error(503, MODEL_ERROR)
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
