import asyncio
import json

from starlette.types import Message

from saleai import middleware
from saleai.main import create_app
from saleai.middleware import BODY_TOO_LARGE, MAX_BODY_BYTES


def test_declared_body_limit_with_cors_and_valid_request(client):
    response = client.post(
        "/shop/intent", content=b" " * (MAX_BODY_BYTES + 1),
        headers={"Content-Type": "application/json", "Origin": "http://localhost:3000"},
    )
    assert response.status_code == 413 and response.json() == {"detail": BODY_TOO_LARGE}
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    data = b'{"text":"Ao so mi"}'
    assert client.post(
        "/shop/intent", content=data + b" " * (MAX_BODY_BYTES - len(data)),
        headers={"Content-Type": "application/json"},
    ).status_code == 200


def test_json_stream_exceeds_limit_without_reading_remaining_chunks():
    messages = iter([
        {"type": "http.request", "body": b" " * MAX_BODY_BYTES, "more_body": True},
        {"type": "http.request", "body": b" ", "more_body": True},
    ])
    output = []

    async def receive() -> Message:
        return next(messages)

    async def send(message: Message) -> None:
        output.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "method": "POST", "scheme": "http",
        "path": "/shop/search", "root_path": "", "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
    }
    asyncio.run(create_app()(scope, receive, send))
    assert output[0]["status"] == 413
    assert json.loads(output[1]["body"]) == {"detail": BODY_TOO_LARGE}


def test_upload_route_applies_json_limit_to_wrong_media_type(client):
    response = client.post(
        "/shop/transcribe", content=b" " * (MAX_BODY_BYTES + 1), headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    response = client.post(
        "/shop/transcribe", content=b"[" * 2000 + b"]" * 2000, headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_audio_upload_uses_its_own_limit_instead_of_json_limit(client, monkeypatch):
    monkeypatch.setattr(middleware, "MAX_BODY_BYTES", 1)
    response = client.post("/shop/transcribe", files={"audio": ("demo.webm", b"\x1aE\xdf\xa3", "audio/webm")})
    assert response.status_code == 200
    assert response.json()["duration_ms"] == 3400
