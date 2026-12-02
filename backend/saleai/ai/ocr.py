"""PaddleOCR-VL 1.6 tùy chọn, ảnh chỉ qua RAM, chỉ dùng model local đã chuẩn bị."""

from __future__ import annotations

import warnings
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Any

from saleai.ai.errors import AIUnavailable, ImageInputError
from saleai.config import Settings

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 4_000_000
MAX_PNG_TEXT_CHUNK = 64 * 1024
MAX_PNG_TEXT_MEMORY = 128 * 1024

# Pillow giải nén metadata trước khi kiểm tra pixel. Đặt giới hạn một lần,
# không thay đổi cấu hình dùng chung trong lúc các request đang chạy.
try:
    from PIL import PngImagePlugin
except ImportError:
    pass  # Pillow vẫn là phụ thuộc tùy chọn; decode_image trả lỗi an toàn nếu thiếu.
else:
    PngImagePlugin.MAX_TEXT_CHUNK = min(PngImagePlugin.MAX_TEXT_CHUNK, MAX_PNG_TEXT_CHUNK)
    PngImagePlugin.MAX_TEXT_MEMORY = min(PngImagePlugin.MAX_TEXT_MEMORY, MAX_PNG_TEXT_MEMORY)

_lock = Lock()
_model: Any = None
_model_key: tuple[str, str] | None = None


def decode_image(data: bytes, content_type: str) -> Any:
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ImageInputError("Ảnh phải có nội dung và không quá 5MB.")
    try:
        from PIL import Image
    except ImportError:
        raise AIUnavailable("Chưa cài bộ đọc ảnh; hãy nhập bảng size thủ công.") from None
    expected = {"image/png": "PNG", "image/jpeg": "JPEG"}.get(content_type.casefold().split(";")[0].strip())
    if expected is None:
        raise ImageInputError("Chỉ nhận ảnh PNG hoặc JPEG.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=[expected]) as image:
                if (
                    image.format != expected
                    or image.width * image.height > MAX_PIXELS
                    or max(image.size) > 4096
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise ImageInputError("Ảnh quá lớn hoặc định dạng chưa hợp lệ.")
                image.verify()
            with Image.open(BytesIO(data), formats=[expected]) as image:
                if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
                    with image.convert("RGBA") as visible, visible.getchannel("A") as alpha:
                        rgb = Image.new("RGB", image.size, "white")
                        rgb.paste(visible, mask=alpha)
                        rgb.info.clear()
                        return rgb
                rgb = image.convert("RGB")
                rgb.info.clear()
                return rgb
    except ImageInputError:
        raise
    except Exception:
        raise ImageInputError("Không đọc được ảnh PNG/JPEG; hãy chọn ảnh khác.") from None


def _pipeline(config: Settings) -> Any:
    global _model, _model_key
    key = config.ocr_layout_model_dir, config.ocr_vl_model_dir
    if not all(value and Path(value).is_dir() for value in key):
        raise AIUnavailable("Chưa cấu hình model OCR local; hãy nhập bảng size thủ công.")
    if _model is None or _model_key != key:
        from paddleocr import PaddleOCRVL

        _model = PaddleOCRVL(
            pipeline_version="v1.6",
            device="cpu",
            layout_detection_model_dir=key[0],
            vl_rec_model_dir=key[1],
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_chart_recognition=False,
            use_seal_recognition=False,
            use_ocr_for_image_block=False,
        )
        _model_key = key
    return _model


def _array(image: Any) -> Any:
    import numpy as np

    return np.asarray(image)[:, :, ::-1].copy()  # Paddle nhận BGR ndarray, không nhận đường dẫn ảnh.


def recognize(image: Any, config: Settings) -> str:
    if config.ai_mode == "mock":
        raise ImageInputError("Chế độ thử không đọc ảnh; hãy nhập bảng size thủ công.")
    if not _lock.acquire(blocking=False):
        raise AIUnavailable("Bộ đọc ảnh đang bận; hãy thử lại hoặc nhập thủ công.")
    try:
        if config.ocr_provider == "2bsolu":
            from saleai.ai.ocr_remote import recognize_remote

            return recognize_remote(image)
        if config.ocr_provider != "local":
            raise AIUnavailable("Cấu hình dịch vụ đọc ảnh chưa hợp lệ.")
        pipeline = _pipeline(config)
        tables = []
        for result in pipeline.predict(input=_array(image)):
            payload = result.json
            payload = payload.get("res", payload)
            for block in payload.get("parsing_res_list", []):
                if block.get("block_label") == "table":
                    content = block.get("block_content")
                    if not isinstance(content, str) or len(content) > 20000:
                        raise ImageInputError("Bảng size chưa rõ; hãy nhập thủ công.")
                    tables.append(content)
                    if len(tables) > 1:
                        raise ImageInputError("Chỉ nhận một bảng size rõ ràng trong ảnh.")
        if len(tables) != 1:
            raise ImageInputError("Không tìm thấy một bảng size rõ ràng trong ảnh.")
        return tables[0]
    except (AIUnavailable, ImageInputError):
        raise
    except Exception:
        raise AIUnavailable("Chưa đọc được bảng size; hãy nhập thủ công.") from None
    finally:
        _lock.release()
