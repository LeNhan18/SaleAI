import sys
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from saleai.ai import ocr
from saleai.ai.errors import AIUnavailable, ImageInputError
from saleai.config import settings
from tests.core.test_size_chart import TABLE


def image_bytes(format="PNG", size=(32, 32)):
    buffer = BytesIO()
    with Image.new("RGB", size, "white") as image:
        image.save(buffer, format=format)
    return buffer.getvalue()


def test_decode_png_jpeg_signature_and_dimensions():
    for format, mime in [("PNG", "image/png"), ("JPEG", "image/jpeg")]:
        with ocr.decode_image(image_bytes(format), mime) as image:
            assert image.mode == "RGB" and image.size == (32, 32)
    for data, mime in [
        (b"bad", "image/png"),
        (image_bytes(), "image/jpeg"),
        (image_bytes(), "image/svg+xml"),
        (image_bytes(size=(4097, 1)), "image/png"),
        (image_bytes(size=(2001, 2000)), "image/png"),
    ]:
        with pytest.raises(ImageInputError):
            ocr.decode_image(data, mime)


def test_local_model_lazy_and_ndarray_only(monkeypatch, tmp_path):
    loaded = []
    sentinel = object()

    class Pipeline:
        def __init__(self, **kwargs):
            loaded.append(kwargs)

        def predict(self, **kwargs):
            assert kwargs["input"] is sentinel
            return [
                SimpleNamespace(
                    json={
                        "res": {
                            "parsing_res_list": [
                                {"block_label": "table", "block_content": TABLE},
                            ]
                        }
                    }
                )
            ]

    monkeypatch.setattr(ocr, "_model", None)
    monkeypatch.setattr(ocr, "_model_key", None)
    monkeypatch.setattr(ocr, "_array", lambda image: sentinel)
    monkeypatch.setitem(sys.modules, "paddleocr", SimpleNamespace(PaddleOCRVL=Pipeline))
    config = replace(settings, ai_mode="live", ocr_layout_model_dir=str(tmp_path), ocr_vl_model_dir=str(tmp_path))
    assert ocr.recognize(object(), config) == TABLE
    assert ocr.recognize(object(), config) == TABLE
    assert len(loaded) == 1 and loaded[0]["pipeline_version"] == "v1.6"
    assert loaded[0]["layout_detection_model_dir"] == str(tmp_path)
    assert loaded[0]["vl_rec_model_dir"] == str(tmp_path)
    assert not loaded[0]["use_doc_orientation_classify"]


def test_mock_never_calls_model_and_missing_model_is_safe(monkeypatch):
    def forbidden(*args):
        raise AssertionError("Mock must not load model")

    monkeypatch.setattr(ocr, "_pipeline", forbidden)
    with pytest.raises(ImageInputError, match="Chế độ thử"):
        ocr.recognize(object(), replace(settings, ai_mode="mock"))
    with pytest.raises(AIUnavailable, match="Chưa đọc được"):
        ocr.recognize(object(), replace(settings, ai_mode="live"))
