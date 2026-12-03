import os

import pytest

from saleai import run_live
from saleai.ai.llm_url import validated_base_url

ENV_NAMES = ("AI_MODE", "LLM_BASE_URL", "LLM_MODEL_NAME", "WHISPER_DEVICE")


@pytest.mark.parametrize("url,normalized", [
    ("http://localhost:8000/v1", "http://localhost:8000/v1"),
    ("https://model.example/v1/", "https://model.example/v1"),
    ("http://127.0.0.1:1/v1", "http://127.0.0.1:1/v1"),
    ("https://model.example:65535/v1///", "https://model.example:65535/v1"),
    ("http://[::1]:8000/v1", "http://[::1]:8000/v1"),
])
def test_configure_accepts_supported_urls_without_starting_server(monkeypatch, url, normalized):
    for name in ENV_NAMES:
        monkeypatch.setenv(name, "previous")
    run_live.configure(url, "synthetic-model", "cpu")
    assert {name: os.environ[name] for name in ENV_NAMES} == {
        "AI_MODE": "live", "LLM_BASE_URL": normalized, "LLM_MODEL_NAME": "synthetic-model", "WHISPER_DEVICE": "cpu",
    }


@pytest.mark.parametrize("url", [
    "http://localhost:0/v1", "http://localhost:bad/v1", "http://localhost:65536/v1",
    "http://localhost:-1/v1", "http://localhost/v1?", "http://localhost/v1#",
    "http://localhost/v1?key=value", "http://localhost/v1#fragment",
    "http://user:password@localhost/v1", "http://@localhost/v1", "http://:@localhost/v1",
    "http://localhost/v1\\", "http://local host/v1", "http://localhost/v1\n",
    "http://local\x00host/v1", "http://localhost/v2", "ftp://localhost/v1", "http:///v1", "",
])
def test_configure_rejects_invalid_url_before_changing_environment(monkeypatch, url):
    for name in ENV_NAMES:
        monkeypatch.setenv(name, "previous")
    with pytest.raises(ValueError, match="URL"):
        run_live.configure(url, "synthetic-model", "cpu")
    assert {name: os.environ[name] for name in ENV_NAMES} == dict.fromkeys(ENV_NAMES, "previous")


@pytest.mark.parametrize("model", ["", " ", "\t\n"])
def test_shared_url_guard_rejects_missing_model(model):
    with pytest.raises(ValueError):
        validated_base_url("http://localhost:8000/v1", model)
