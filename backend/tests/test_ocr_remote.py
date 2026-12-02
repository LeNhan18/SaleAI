import asyncio
import json
from contextlib import asynccontextmanager
from io import BytesIO

import httpx
import pytest
from PIL import Image

from saleai.ai import ocr_remote
from saleai.ai.errors import AIUnavailable, ImageInputError
from saleai.ai.ocr_remote import URL, recognize_remote

RESULT = {
    "status": "success", "truncated": False, "deadlineExceeded": False, "pagesFailed": 0, "pageCount": 1,
    "pagesOcr": [1], "text": "Bảng hư cấu",
}


@pytest.mark.parametrize("status,extra,error", [
    (200, {}, None),
    (200, {"truncated": True}, ImageInputError),
    (200, {"pagesOcr": []}, ImageInputError),
    (200, {"pagesFailed": False}, ImageInputError),
    (200, {"pagesFailed": 0.0}, ImageInputError),
    (200, {"pageCount": True}, ImageInputError),
    (200, {"pageCount": 1.0}, ImageInputError),
    (200, {"pagesOcr": [True]}, ImageInputError),
    (200, {"pagesOcr": [1.0]}, ImageInputError),
    (307, {}, AIUnavailable),
])
def test_remote_ocr_uses_sanitized_pixels_and_complete_results(monkeypatch, status, extra, error):
    @asynccontextmanager
    async def stream(client, method, url, **kwargs):
        assert (method, url) == ("POST", URL)
        assert client.follow_redirects is False
        name, raw, mime = kwargs["files"]["file"]
        assert (name, mime) == ("size-chart.png", "image/png")
        with Image.open(BytesIO(raw)) as sent:
            assert not sent.info and sent.getpixel((0, 0)) == (255, 0, 0)
        body = json.dumps(RESULT | extra).encode()
        yield httpx.Response(status, stream=httpx.ByteStream(body))

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    with Image.new("RGB", (4, 3), "red") as image:
        image.info["comment"] = "metadata giả"
        if error:
            with pytest.raises(error):
                recognize_remote(image)
        else:
            assert recognize_remote(image) == RESULT["text"]


@pytest.mark.parametrize("mode", ["RGBA", "P"])
def test_remote_ocr_sends_only_visible_png_pixels(monkeypatch, mode):
    from saleai.ai.ocr import decode_image

    @asynccontextmanager
    async def stream(client, method, url, **kwargs):
        with Image.open(BytesIO(kwargs["files"]["file"][1])) as sent:
            assert [sent.getpixel((x, 0)) for x in range(3)] == [(255, 255, 255), (128, 128, 128), (230, 40, 25)]
        yield httpx.Response(200, stream=httpx.ByteStream(json.dumps(RESULT).encode()))

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    original = BytesIO()
    with Image.new(mode, (3, 1)) as image:
        if mode == "RGBA":
            image.putdata([(15, 33, 87, 0), (0, 0, 0, 127), (230, 40, 25, 255)])
        else:
            image.putpalette([15, 33, 87, 0, 0, 0, 230, 40, 25])
            image.putdata([0, 1, 2])
            image.info["transparency"] = bytes([0, 127, 255])
        image.save(original, format="PNG")
    with decode_image(original.getvalue(), "image/png") as decoded:
        assert recognize_remote(decoded) == RESULT["text"]


def test_remote_ocr_closes_a_response_that_keeps_streaming(monkeypatch):
    closed = False

    class SlowResponse(httpx.AsyncByteStream):
        async def __aiter__(self):
            while True:
                yield b"x"
                await asyncio.sleep(0.005)

        async def aclose(self):
            nonlocal closed
            closed = True

    @asynccontextmanager
    async def stream(client, method, url, **kwargs):
        response = httpx.Response(200, stream=SlowResponse())
        try:
            yield response
        finally:
            await response.aclose()

    monkeypatch.setattr(httpx.AsyncClient, "stream", stream)
    monkeypatch.setattr(ocr_remote, "REMOTE_TIMEOUT", 0.04)
    with Image.new("RGB", (4, 3)) as image, pytest.raises(AIUnavailable, match="phản hồi quá lâu"):
        recognize_remote(image)
    assert closed
