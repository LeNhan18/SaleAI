"""Dịch vụ PaddleOCR cho ảnh bảng size. Chỉ gửi pixel của ảnh đã kiểm tra."""

import json
from io import BytesIO
from typing import TYPE_CHECKING

from saleai.ai.errors import AIUnavailable, ImageInputError

if TYPE_CHECKING:
    from PIL.Image import Image as PillowImage

URL = "https://test-ai-ocr.2bsolu.com/api/ocr/raw"


def recognize_remote(image: "PillowImage") -> str:
    import httpx
    from PIL import Image

    data = BytesIO()
    with Image.frombytes("RGB", image.size, image.tobytes()) as clean:
        clean.save(data, format="PNG")
    with httpx.stream(
        "POST", URL, params={"dpi": 200, "enhance": "false", "allow_fallback": "false"},
        files={"file": ("size-chart.png", data.getvalue(), "image/png")}, timeout=20, follow_redirects=False,
        headers={"Accept-Encoding": "identity"},
    ) as response:
        if response.status_code != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
            raise AIUnavailable("Dịch vụ đọc ảnh chưa sẵn sàng.")
        raw = bytearray()
        for chunk in response.iter_raw(chunk_size=8192):
            raw.extend(chunk)
            if len(raw) > 100_000:
                raise ImageInputError("Kết quả đọc bảng quá lớn.")
    result = json.loads(raw)
    if (not isinstance(result, dict) or result.get("status") != "success" or result.get("truncated") is not False
            or result.get("deadlineExceeded") is not False or result.get("pagesFailed") != 0
            or result.get("pageCount") != 1 or result.get("pagesOcr") != [1]
            or not isinstance(result.get("text"), str)):
        raise ImageInputError("Chưa đọc được đầy đủ bảng size.")
    return result["text"]
