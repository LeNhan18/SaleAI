import asyncio
import json
from dataclasses import replace

import pytest
from fastapi import Request
from starlette import formparsers
from starlette.responses import JSONResponse

from saleai import body_deadline
from saleai.config import settings
from saleai.main import create_app
from saleai.routers import ocr, voice
from saleai.schemas.shop import SizeChart, TranscribeResponse

BOUNDARY = b"saleai-deadline-test"


def scope_for(path, multipart=False):
    content_type = b"multipart/form-data; boundary=" + BOUNDARY if multipart else b"application/json"
    return {
        "type": "http", "asgi": {"version": "3.0"}, "method": "POST", "scheme": "http",
        "path": path, "root_path": "", "query_string": b"",
        "headers": [(b"content-type", content_type)],
    }


def multipart_body(path):
    name = b"image" if path == "/shop/ocr/size-chart" else b"audio"
    head = (
        b"--" + BOUNDARY + b'\r\nContent-Disposition: form-data; name="' + name
        + b'"; filename="synthetic.bin"\r\nContent-Type: application/octet-stream\r\n\r\n'
    )
    tail = b"\r\n"
    if name == b"image":
        tail += (
            b"--" + BOUNDARY + b'\r\nContent-Disposition: form-data; name="measure_type"\r\n\r\ngarment\r\n'
        )
    return head + b"synthetic", tail + b"--" + BOUNDARY + b"--\r\n"


def mock_app():
    return create_app(replace(settings, ai_mode="mock", catalog_mode="mock", ocr_enabled=True))


def track_ram_files(monkeypatch):
    created = []
    original = formparsers.SpooledTemporaryFile

    def factory(*args, **kwargs):
        file = original(*args, **kwargs)
        created.append(file)
        return file

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", factory)
    return created


@pytest.mark.parametrize("path", ["/shop/intent", "/shop/transcribe", "/shop/ocr/size-chart"])
def test_cumulative_slow_drip_has_absolute_body_deadline(path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(body_deadline, "monotonic", lambda: clock[0])
    monkeypatch.setattr(body_deadline, "BODY_READ_SECONDS", 10)
    files = track_ram_files(monkeypatch)
    multipart = path != "/shop/intent"
    head, tail = multipart_body(path) if multipart else (b'{"text":"', b'"}')
    chunks = iter([head, b"a", b"b", tail])
    sent = []
    reads = []

    async def receive():
        chunk = next(chunks)
        clock[0] += 3
        reads.append(clock[0])
        await asyncio.sleep(0)
        return {"type": "http.request", "body": chunk, "more_body": len(reads) < 4}

    async def send(message):
        sent.append(message)

    asyncio.run(mock_app()(scope_for(path, multipart), receive, send))
    assert reads == [3, 6, 9, 12]
    assert sent[0]["status"] == 408
    assert (b"connection", b"close") in sent[0]["headers"]
    assert json.loads(sent[1]["body"]) == {"detail": body_deadline.BODY_TIMEOUT_DETAIL}
    if multipart:
        assert files and all(file.closed and not file._rolled for file in files)


@pytest.mark.parametrize("path", ["/shop/intent", "/shop/transcribe", "/shop/ocr/size-chart"])
def test_idle_body_read_times_out_and_closes_partial_upload(path, monkeypatch):
    monkeypatch.setattr(body_deadline, "BODY_READ_SECONDS", 0.01)
    files = track_ram_files(monkeypatch)
    multipart = path != "/shop/intent"
    head = multipart_body(path)[0] if multipart else b'{"text":"'
    sent = []

    async def exercise():
        first = True

        async def receive():
            nonlocal first
            if first:
                first = False
                return {"type": "http.request", "body": head, "more_body": True}
            await asyncio.Event().wait()
            raise AssertionError("Unreachable")

        async def send(message):
            sent.append(message)

        await asyncio.wait_for(mock_app()(scope_for(path, multipart), receive, send), 1)

    asyncio.run(exercise())
    assert sent[0]["status"] == 408 and (b"connection", b"close") in sent[0]["headers"]
    if multipart:
        assert files and all(file.closed and not file._rolled for file in files)


def test_complete_json_body_can_process_and_receive_disconnect_after_deadline(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(body_deadline, "monotonic", lambda: clock[0])
    app = mock_app()
    sent = []

    @app.post("/deadline-json")
    async def process(request: Request):
        assert await request.body() == b"{}"
        clock[0] = 100
        assert (await request.receive())["type"] == "http.disconnect"
        return JSONResponse({"processed": True})

    messages = iter([
        {"type": "http.request", "body": b"{}", "more_body": False},
        {"type": "http.disconnect"},
    ])

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    asyncio.run(app(scope_for("/deadline-json"), receive, send))
    assert sent[0]["status"] == 200 and json.loads(sent[1]["body"]) == {"processed": True}


@pytest.mark.parametrize("path", ["/shop/transcribe", "/shop/ocr/size-chart"])
def test_upload_can_finish_processing_after_body_deadline(path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(body_deadline, "monotonic", lambda: clock[0])
    files = track_ram_files(monkeypatch)
    head, tail = multipart_body(path)
    sent = []
    calls = []

    def process(*args):
        clock[0] = 100
        calls.append(True)
        if path == "/shop/transcribe":
            return TranscribeResponse(transcript="synthetic", duration_ms=1000)
        return SizeChart(measure_type="garment", rows=[{"size": "L", "chest_cm": 100}])

    monkeypatch.setattr(voice.stt, "transcribe", process)
    monkeypatch.setattr(ocr, "read_size_chart", process)

    async def receive():
        return {"type": "http.request", "body": head + tail, "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(mock_app()(scope_for(path, True), receive, send))
    assert sent[0]["status"] == 200 and calls == [True]
    assert files and all(file.closed and not file._rolled for file in files)


def test_final_upload_chunk_can_finish_parser_work_after_deadline(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(body_deadline, "monotonic", lambda: clock[0])
    original_write = formparsers.UploadFile.write

    async def delayed_write(upload, data):
        # Toàn bộ HTTP body đã tới; thời gian ghi RAM/parser không phải lần nhận tiếp theo.
        clock[0] = 100
        await original_write(upload, data)

    monkeypatch.setattr(formparsers.UploadFile, "write", delayed_write)
    monkeypatch.setattr(voice.stt, "transcribe", lambda *args: TranscribeResponse(
        transcript="synthetic", duration_ms=1000,
    ))
    head, tail = multipart_body("/shop/transcribe")
    sent = []

    async def receive():
        return {"type": "http.request", "body": head + tail, "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(mock_app()(scope_for("/shop/transcribe", True), receive, send))
    assert clock[0] == 100 and sent[0]["status"] == 200
