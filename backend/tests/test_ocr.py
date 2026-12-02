import sys
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image, PngImagePlugin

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


@pytest.mark.parametrize("format", ["TIFF", "BMP", "GIF"])
@pytest.mark.parametrize("mime", ["image/png", "image/jpeg"])
def test_wrong_image_format_never_invokes_unrelated_parser(monkeypatch, format, mime):
    data = image_bytes(format, size=(8, 8))
    Image.init()
    called = []
    _, accept = Image.OPEN[format]

    def forbidden(*args, **kwargs):
        called.append(True)
        raise AssertionError("An unrelated parser must not inspect the upload")

    monkeypatch.setitem(Image.OPEN, format, (forbidden, accept))
    with pytest.raises(ImageInputError):
        ocr.decode_image(data, mime)
    assert not called


@pytest.mark.parametrize("values", [
    ["x" * (ocr.MAX_PNG_TEXT_CHUNK + 1)],
    ["x" * 50_000] * 3,
])
def test_png_compressed_text_limits_apply_before_pixel_decode(values):
    metadata = PngImagePlugin.PngInfo()
    for index, value in enumerate(values):
        metadata.add_text(f"synthetic-{index}", value, zip=True)
    encoded = BytesIO()
    with Image.new("RGB", (8, 8), "white") as image:
        image.save(encoded, format="PNG", pnginfo=metadata)
    assert len(encoded.getvalue()) < 4096
    with pytest.raises(ImageInputError):
        ocr.decode_image(encoded.getvalue(), "image/png")


@pytest.mark.parametrize("mode", ["RGB", "RGBA"])
def test_decode_drops_small_png_metadata_and_preserves_visible_pixels(mode):
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("comment", "synthetic-small-metadata", zip=True)
    encoded = BytesIO()
    color = (5, 10, 15) if mode == "RGB" else (5, 10, 15, 0)
    with Image.new(mode, (8, 8), color) as image:
        image.save(encoded, format="PNG", pnginfo=metadata)
    with ocr.decode_image(encoded.getvalue(), "image/png") as decoded:
        assert decoded.mode == "RGB" and decoded.info == {}
        assert decoded.getpixel((0, 0)) == ((5, 10, 15) if mode == "RGB" else (255, 255, 255))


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
