import tempfile
from dataclasses import replace
from time import sleep
from types import SimpleNamespace

from saleai.ai import ocr
from saleai.ai.errors import AIUnavailable
from saleai.routers import ocr as router
from tests.core.test_size_chart import TABLE
from tests.test_ocr import image_bytes

URL = "/shop/ocr/size-chart"


def setup_ocr(client, monkeypatch, text=TABLE):
    client.app.state.settings = replace(client.app.state.settings, ai_mode="live", ocr_enabled=True)

    class Pipeline:
        def predict(self, **kwargs):
            return [SimpleNamespace(json={"parsing_res_list": [{"block_label": "table", "block_content": text}]})]

    monkeypatch.setattr(ocr, "_pipeline", lambda config: Pipeline())
    monkeypatch.setattr(ocr, "_array", lambda image: object())


def upload(client, data=None, measure_type="garment", mime="image/png"):
    return client.post(
        URL,
        files={"image": ("chart.png", data if data is not None else image_bytes(), mime)},
        data={"measure_type": measure_type},
    )


def test_ocr_api_returns_chart_requires_type_and_has_safe_fallback(client, monkeypatch):
    assert upload(client).status_code == 404
    setup_ocr(client, monkeypatch)
    for kind in ["garment", "body"]:
        response = upload(client, measure_type=kind)
        assert response.status_code == 200
        assert response.json()["measure_type"] == kind
        assert response.json()["rows"][1]["chest_cm"] == 102
    assert upload(client, measure_type="unknown").status_code == 422
    assert upload(client, data=b"broken image").status_code == 422
    assert client.post(URL, files={"image": ("chart.png", image_bytes(), "image/png")}).status_code == 422
    client.app.state.settings = replace(client.app.state.settings, ai_mode="mock")
    assert upload(client).status_code == 422


def test_ocr_api_accepts_a_waist_only_chart(client, monkeypatch):
    setup_ocr(client, monkeypatch, text="Size | Vòng eo (cm)\nM | 74\nL | 82")
    response = upload(client, measure_type="body")
    assert response.status_code == 200
    assert response.json() == {
        "measure_type": "body",
        "rows": [
            {"size": "M", "waist_cm": 74, "chest_cm": None, "shoulder_cm": None, "length_cm": None},
            {"size": "L", "waist_cm": 82, "chest_cm": None, "shoulder_cm": None, "length_cm": None},
        ],
    }


def test_ocr_large_upload_never_rolls_to_disk(client, monkeypatch):
    setup_ocr(client, monkeypatch)

    def forbidden(*args, **kwargs):
        raise AssertionError("Images must never touch disk")

    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", forbidden)
    assert upload(client, data=image_bytes() + b"x" * (2 * 1024 * 1024)).status_code == 200
    assert upload(client, data=image_bytes() + b"x" * ocr.MAX_IMAGE_BYTES).status_code == 413
    assert upload(client, data=image_bytes() + b"x" * (ocr.MAX_IMAGE_BYTES + 65536)).status_code == 413


def test_ocr_parse_model_errors_and_timeout_are_safe(client, monkeypatch):
    setup_ocr(client, monkeypatch, text="Size | Ngực (cm)\nL | 98-104")
    assert upload(client).status_code == 422

    def unavailable(*args):
        raise AIUnavailable("Chưa cấu hình model OCR local; hãy nhập bảng size thủ công.")

    monkeypatch.setattr(ocr, "_pipeline", unavailable)
    response = upload(client)
    assert response.status_code == 502 and isinstance(response.json()["detail"], str)
    monkeypatch.setattr(router, "OCR_TIMEOUT", 0.01)

    def slow(*args):
        sleep(0.03)

    monkeypatch.setattr(router, "read_size_chart", slow)
    assert upload(client).status_code == 504
