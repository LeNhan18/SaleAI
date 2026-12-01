import json
from contextlib import contextmanager
from io import BytesIO

import httpx
import pytest
from PIL import Image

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
    (307, {}, AIUnavailable),
])
def test_remote_ocr_uses_sanitized_pixels_and_complete_results(monkeypatch, status, extra, error):
    @contextmanager
    def stream(method, url, **kwargs):
        assert (method, url) == ("POST", URL)
        assert kwargs["follow_redirects"] is False
        name, raw, mime = kwargs["files"]["file"]
        assert (name, mime) == ("size-chart.png", "image/png")
        with Image.open(BytesIO(raw)) as sent:
            assert not sent.info and sent.getpixel((0, 0)) == (255, 0, 0)
        body = json.dumps(RESULT | extra).encode()
        yield httpx.Response(status, stream=httpx.ByteStream(body))

    monkeypatch.setattr(httpx, "stream", stream)
    with Image.new("RGB", (4, 3), "red") as image:
        image.info["comment"] = "metadata giả"
        if error:
            with pytest.raises(error):
                recognize_remote(image)
        else:
            assert recognize_remote(image) == RESULT["text"]
