import asyncio
import json
import struct
import wave
from contextlib import asynccontextmanager
from dataclasses import replace
from io import BytesIO
from queue import Empty, Queue
from threading import Event

import httpx
import pytest

from saleai.ai import stt, stt_audio, stt_remote, stt_stream
from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.config import settings

CONFIG = replace(settings, ai_mode="live", stt_stream_provider="remote", stt_remote_base_url="https://stt.invalid")
WEBM = b"\x1aE\xdf\xa3synthetic"
PCM = struct.pack("<1600f", *([0.25] * 1600))


@pytest.mark.parametrize("url", [
    "", "http://outside.invalid", "https://stt.invalid/api/stt", "https://user:password@stt.invalid",
    "https://stt.invalid?q=secret", "https://stt.invalid#part", "https://stt.invalid:bad",
    "https://stt.invalid:0", "https://stt.invalid:99999", "https://stt.invalid\\evil", "https://stt.invalid\n",
])
def test_remote_url_rejects_unsafe_or_ambiguous_configuration(url):
    with pytest.raises(AIUnavailable):
        stt_remote.endpoint(replace(CONFIG, stt_remote_base_url=url), "stream", websocket=True)


def test_remote_urls_and_secret_headers_stay_in_server_configuration():
    assert stt_remote.endpoint(CONFIG, "transcribe") == "https://stt.invalid/api/stt/transcribe"
    assert stt_remote.endpoint(CONFIG, "stream", websocket=True) == "wss://stt.invalid/api/stt/stream"
    assert stt_remote.endpoint(replace(CONFIG, stt_remote_base_url="http://127.0.0.1:9000/"), "stream",
                               websocket=True) == "ws://127.0.0.1:9000/api/stt/stream"
    config = replace(CONFIG, stt_api_key="synthetic-key")
    assert stt_remote.headers(config) == {"X-API-Key": "synthetic-key"}
    assert "synthetic-key" not in repr(config)
    with pytest.raises(AIUnavailable):
        stt_remote.headers(replace(CONFIG, stt_api_key="bad\r\nHeader: value"))


def fake_http(monkeypatch, payload, status=200, encoding="identity"):
    state = {"closed": False}

    @asynccontextmanager
    async def stream(client, method, url, **kwargs):
        assert method == "POST" and url == "https://stt.invalid/api/stt/transcribe"
        assert kwargs["files"]["file"] == ("audio.wav", b"synthetic-wav", "audio/wav")
        response = httpx.Response(status, headers={"Content-Encoding": encoding}, stream=httpx.ByteStream(payload))
        try:
            yield response
        finally:
            await response.aclose()
            state["closed"] = True

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    return state


def test_remote_post_routes_without_local_model_and_keeps_decoded_duration(monkeypatch):
    state = fake_http(monkeypatch, json.dumps({"status": "success", "text": " áo trắng ",
                                              "durationSeconds": 999}).encode())
    monkeypatch.setattr(stt_audio, "wav_bytes", lambda *args: (b"synthetic-wav", 5400))
    monkeypatch.setattr(stt, "_duration", lambda *args: pytest.fail("Local model path must not run"))
    result = stt.transcribe(WEBM, "audio/webm", CONFIG)
    assert result.transcript == "áo trắng" and result.duration_ms == 5400
    assert state["closed"]


@pytest.mark.parametrize("payload,status,encoding,error", [
    (b'{}', 401, "identity", AIUnavailable),
    (b'{}', 302, "identity", AIUnavailable),
    (b'{}', 503, "identity", ServiceBusy),
    (b'{}', 429, "identity", ServiceBusy),
    (b'bad-json', 200, "identity", AIUnavailable),
    (b'[]', 200, "identity", AIUnavailable),
    (b'{"text":4}', 200, "identity", AIUnavailable),
    (b'{"status":"error","text":"provider-secret"}', 200, "identity", AIUnavailable),
    (json.dumps({"text": "x" * 8001}).encode(), 200, "identity", AIUnavailable),
    (b'x' * 64001, 200, "identity", AIUnavailable),
    (b'{}', 200, "gzip", AIUnavailable),
])
def test_remote_http_rejects_errors_unbounded_or_invalid_results(monkeypatch, payload, status, encoding, error):
    state = fake_http(monkeypatch, payload, status, encoding)
    with pytest.raises(error) as caught:
        asyncio.run(stt_remote._post(b"synthetic-wav", CONFIG))
    assert "provider-secret" not in str(caught.value) and state["closed"]


def test_remote_http_total_deadline_closes_slow_response(monkeypatch):
    closed = Event()

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                yield b" "
                await asyncio.sleep(0.01)

        async def aclose(self):
            closed.set()

    @asynccontextmanager
    async def stream(*args, **kwargs):
        response = httpx.Response(200, stream=Slow())
        try:
            yield response
        finally:
            await response.aclose()

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    monkeypatch.setattr(stt_remote, "REQUEST_TIMEOUT", 0.04)
    with pytest.raises(AIUnavailable):
        asyncio.run(stt_remote._post(b"synthetic-wav", CONFIG))
    assert closed.is_set()


class Socket:
    def __init__(self, *, final=True):
        self.queue = Queue()
        self.closed = False
        self.frames = []
        self.final = final
        self.queue.put(json.dumps({"type": "ready", "sampleRate": 16000}))

    def send(self, payload):
        self.frames.append(payload)
        if payload == bytes(6400):
            if self.final:
                self.queue.put(json.dumps({"type": "final", "text": "áo trắng"}))
        else:
            self.queue.put(json.dumps({"type": "partial", "text": "áo"}))

    def recv(self, timeout):
        try:
            return self.queue.get(timeout=timeout)
        except Empty:
            raise TimeoutError from None

    def close(self):
        self.closed = True


def fake_socket(monkeypatch, socket=None):
    socket = socket or Socket()

    def connect(url, auth):
        assert url == "wss://stt.invalid/api/stt/stream"
        assert auth == {}
        return socket

    monkeypatch.setattr(stt_remote, "_open_stream", connect)

    def blocks(*args, **kwargs):
        yield PCM
        yield PCM

    monkeypatch.setattr(stt_audio, "pcm_bytes", blocks)
    return socket


def test_websocket_redirect_never_attempts_a_second_origin_or_forwards_key(monkeypatch):
    from websockets.datastructures import Headers
    from websockets.exceptions import InvalidStatus
    from websockets.http11 import Response
    from websockets.sync.client import reconnect

    calls = []

    def opened(connection, deadline):
        calls.append(connection.uri)
        raise InvalidStatus(Response(302, "Found", Headers({"Location": "wss://other.invalid/steal"})))

    monkeypatch.setattr(reconnect, "open_connection", opened)
    with pytest.raises(InvalidStatus):
        stt_remote._open_stream("wss://stt.invalid/api/stt/stream", {"X-API-Key": "synthetic-key"})
    assert calls == ["wss://stt.invalid/api/stt/stream"]


def test_remote_stream_deduplicates_partial_and_excludes_silence_from_duration(monkeypatch):
    socket = fake_socket(monkeypatch)
    audio = stt_stream.AudioBuffer()
    partials = []
    result = stt_stream.recognize(audio, "webm", CONFIG, partials.append)
    assert partials == ["áo"] and result.transcript == "áo trắng" and result.duration_ms == 200
    assert socket.frames[:2] == [PCM, PCM] and socket.closed and audio.cancelled


@pytest.mark.parametrize("frame", [
    "bad-json", "[]", b"unexpected-binary", json.dumps({"type": "ready", "sampleRate": 8000}),
    json.dumps({"type": "partial", "text": 1}), json.dumps({"type": "error", "detail": "provider-secret"}),
    json.dumps({"type": "final", "text": ""}),
])
def test_stream_invalid_upstream_never_leaks_provider_message_and_closes(monkeypatch, frame):
    socket = Socket()
    socket.queue = Queue()
    socket.queue.put(frame)
    fake_socket(monkeypatch, socket)
    audio = stt_stream.AudioBuffer()
    with pytest.raises((AIUnavailable, AudioInputError)) as caught:
        stt_remote.recognize_remote(audio, "webm", CONFIG, lambda text: None)
    assert "provider-secret" not in str(caught.value)
    assert socket.closed and audio.cancelled


def test_stream_deadline_closes_upstream_and_decoder(monkeypatch):
    socket = fake_socket(monkeypatch, Socket(final=False))
    monkeypatch.setattr(stt, "MAX_SECONDS", 0.06)
    audio = stt_stream.AudioBuffer()
    with pytest.raises(AIUnavailable, match="quá lâu"):
        stt_remote.recognize_remote(audio, "webm", CONFIG, lambda text: None)
    assert socket.closed and audio.cancelled


def test_upstream_disconnect_wakes_a_decoder_waiting_for_audio(monkeypatch):
    socket = fake_socket(monkeypatch)
    ended = Event()
    audio = stt_stream.AudioBuffer()

    def blocks(*args, **kwargs):
        try:
            yield audio.read(10)
        finally:
            ended.set()

    def broken(**kwargs):
        raise OSError("provider-secret")

    monkeypatch.setattr(stt_audio, "pcm_bytes", blocks)
    socket.recv = broken
    with pytest.raises(AIUnavailable) as caught:
        stt_remote.recognize_remote(audio, "webm", CONFIG, lambda text: None)
    assert ended.wait(1) and socket.closed and audio.cancelled
    assert "provider-secret" not in str(caught.value)


def wav(rate=16000, channels=1, samples=None):
    output = BytesIO()
    frames = samples if samples is not None else [8192, -8192] * (rate // 10) * channels
    with wave.open(output, "wb") as target:
        target.setnchannels(channels)
        target.setsampwidth(2)
        target.setframerate(rate)
        target.writeframes(struct.pack("<" + "h" * len(frames), *frames))
    return output.getvalue()


@pytest.mark.parametrize("rate,channels", [(8000, 1), (16000, 1), (48000, 1), (48000, 2)])
def test_native_conversion_resamples_and_trims_plane_padding_in_memory(rate, channels):
    pytest.importorskip("av")
    audio = stt_stream.BufferedAudioBuffer(wav(rate, channels))
    converted, duration = stt_audio.wav_bytes(audio, "wav")
    with wave.open(BytesIO(converted), "rb") as output:
        assert (output.getframerate(), output.getnchannels(), output.getsampwidth()) == (16000, 1, 2)
        assert output.getnframes() == 3200
    assert duration == 200
    source = stt_stream.BufferedAudioBuffer(wav(rate, channels))
    floating = b"".join(stt_audio.pcm_bytes(source, "wav", floating=True))
    assert len(floating) == 3200 * 4


def test_native_float_pcm_is_little_endian_and_duration_limit_is_inclusive(monkeypatch):
    pytest.importorskip("av")
    audio = stt_stream.BufferedAudioBuffer(wav(samples=[8192, -8192] * 800))
    pcm = b"".join(stt_audio.pcm_bytes(audio, "wav", floating=True))
    assert struct.unpack("<ff", pcm[:8]) == (0.25, -0.25)
    monkeypatch.setattr(stt, "MAX_SECONDS", 0.1)
    assert stt_audio.wav_bytes(stt_stream.BufferedAudioBuffer(wav(samples=[0] * 1600)), "wav")[1] == 100
    with pytest.raises(AudioInputError):
        stt_audio.wav_bytes(stt_stream.BufferedAudioBuffer(wav(samples=[0] * 1601)), "wav")


def test_cancelled_audio_and_empty_audio_never_reach_service():
    pytest.importorskip("av")
    audio = stt_stream.BufferedAudioBuffer(wav())
    audio.finish(cancel=True)
    with pytest.raises(AudioInputError):
        stt_audio.wav_bytes(audio, "wav")
    with pytest.raises(AudioInputError):
        stt_audio.wav_bytes(stt_stream.BufferedAudioBuffer(wav(samples=[])), "wav")
