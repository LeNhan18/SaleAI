"""Dịch vụ PaddleOCR cho ảnh bảng size. Chỉ gửi pixel của ảnh đã kiểm tra."""

import asyncio
import json
from io import BytesIO
from typing import TYPE_CHECKING

from saleai.ai.errors import AIUnavailable, ImageInputError

if TYPE_CHECKING:
    from PIL.Image import Image as PillowImage

URL = "https://test-ai-ocr.2bsolu.com/api/ocr/raw"
REMOTE_TIMEOUT = 12.0
MAX_RESPONSE_BYTES = 100_000


async def _request(png: bytes) -> bytearray:
    import httpx

    try:
        async with asyncio.timeout(REMOTE_TIMEOUT), httpx.AsyncClient(
            timeout=REMOTE_TIMEOUT, follow_redirects=False,
        ) as client, client.stream(
            "POST", URL, params={"dpi": 200, "enhance": "false", "allow_fallback": "false"},
            files={"file": ("size-chart.png", png, "image/png")}, headers={"Accept-Encoding": "identity"},
        ) as response:
            if response.status_code != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
                raise AIUnavailable("Dịch vụ đọc ảnh chưa sẵn sàng.")
            raw = bytearray()
            async for chunk in response.aiter_raw():
                if len(raw) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise ImageInputError("Kết quả đọc bảng quá lớn.")
                raw.extend(chunk)
            return raw
    except (TimeoutError, httpx.TimeoutException):
        raise AIUnavailable("Dịch vụ đọc ảnh phản hồi quá lâu; hãy thử lại hoặc nhập thủ công.") from None


def recognize_remote(image: "PillowImage") -> str:
    from PIL import Image

    data = BytesIO()
    with Image.frombytes("RGB", image.size, image.tobytes()) as clean:
        clean.save(data, format="PNG")
    result = json.loads(asyncio.run(_request(data.getvalue())))
    if (not isinstance(result, dict) or result.get("status") != "success" or result.get("truncated") is not False
            or result.get("deadlineExceeded") is not False
            or type(result.get("pagesFailed")) is not int or result["pagesFailed"] != 0
            or type(result.get("pageCount")) is not int or result["pageCount"] != 1
            or result.get("pagesOcr") != [1] or type(result["pagesOcr"][0]) is not int
            or not isinstance(result.get("text"), str)):
        raise ImageInputError("Chưa đọc được đầy đủ bảng size.")
    return result["text"]
