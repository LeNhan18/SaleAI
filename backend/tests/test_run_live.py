import json
import os
import subprocess
import sys

import pytest

from saleai import run_live
from saleai.ai.llm_url import validated_base_url

ENV_NAMES = ("AI_MODE", "LLM_BASE_URL", "LLM_MODEL_NAME", "STT_STREAM_PROVIDER", "STT_REMOTE_BASE_URL")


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
    run_live.configure(url, "synthetic-model", run_live.DEFAULT_STT_URL)
    assert {name: os.environ[name] for name in ENV_NAMES} == {
        "AI_MODE": "live", "LLM_BASE_URL": normalized, "LLM_MODEL_NAME": "synthetic-model",
        "STT_STREAM_PROVIDER": "remote", "STT_REMOTE_BASE_URL": run_live.DEFAULT_STT_URL,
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
        run_live.configure(url, "synthetic-model", run_live.DEFAULT_STT_URL)
    assert {name: os.environ[name] for name in ENV_NAMES} == dict.fromkeys(ENV_NAMES, "previous")


@pytest.mark.parametrize("model", ["", " ", "\t\n"])
def test_shared_url_guard_rejects_missing_model(model):
    with pytest.raises(ValueError):
        validated_base_url("http://localhost:8000/v1", model)


@pytest.mark.parametrize("url,normalized", [
    ("https://stt.example/", "https://stt.example"),
    ("https://stt.example:8443", "https://stt.example:8443"),
    ("http://localhost:8001", "http://localhost:8001"),
    ("http://127.0.0.1:8001", "http://127.0.0.1:8001"),
    ("http://[::1]:8001/", "http://[::1]:8001"),
])
def test_stt_domain_supports_https_and_loopback_development(monkeypatch, url, normalized):
    for name in ENV_NAMES:
        monkeypatch.setenv(name, "previous")
    run_live.configure("http://localhost:8000/v1", "synthetic-model", url)
    assert os.environ["STT_STREAM_PROVIDER"] == "remote"
    assert os.environ["STT_REMOTE_BASE_URL"] == normalized


@pytest.mark.parametrize("url", [
    "", "http://stt.example", "https://stt.example/api/stt", "https://user:key@stt.example",
    "https://stt.example?", "https://stt.example#", "https://stt.example:0",
    "https://stt.example:65536", "https://stt.example:bad", "https://stt.example\\evil",
    "https://stt.example\n", "https://stt.exam\x00ple", "ftp://stt.example",
])
def test_bad_stt_url_preserves_entire_previous_environment(monkeypatch, url):
    for name in ENV_NAMES:
        monkeypatch.setenv(name, "previous")
    with pytest.raises(ValueError, match="STT"):
        run_live.configure("http://localhost:8000/v1", "synthetic-model", url)
    assert {name: os.environ[name] for name in ENV_NAMES} == dict.fromkeys(ENV_NAMES, "previous")


@pytest.mark.parametrize("process_url,cli_url,expected", [
    ("", None, run_live.DEFAULT_STT_URL),
    ("https://configured-stt.example", None, "https://configured-stt.example"),
    ("https://configured-stt.example", "https://chosen-stt.example/", "https://chosen-stt.example"),
])
def test_live_cli_sets_remote_provider_before_settings_import(process_url, cli_url, expected):
    # A fresh process catches dataclass import-time capture that monkeypatching Settings would hide.
    code = """
import json,sys,types
def run(*args,**kwargs):
    from saleai.config import settings
    print(json.dumps({'mode':settings.ai_mode,'provider':settings.stt_stream_provider,
                     'url':settings.stt_remote_base_url,'whisper_fields':[
                         name for name in settings.__dataclass_fields__ if name.startswith('whisper_')]}))
sys.modules['uvicorn']=types.SimpleNamespace(run=run)
from saleai.run_live import main
main()
"""
    args = [sys.executable, "-c", code, "--base-url", "http://localhost:8000/v1", "--model", "synthetic-model"]
    if cli_url is not None:
        args.extend(["--stt-url", cli_url])
    result = subprocess.run(args, capture_output=True, text=True, timeout=15, check=True, env={
        **os.environ, "AI_MODE": "mock", "STT_STREAM_PROVIDER": "zipformer", "STT_REMOTE_BASE_URL": process_url,
    })
    assert json.loads(result.stdout) == {"mode": "live", "provider": "remote", "url": expected, "whisper_fields": []}


def test_removed_whisper_cli_option_is_rejected():
    result = subprocess.run(
        [sys.executable, "-m", "saleai.run_live", "--whisper-device", "cpu"],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 2
    assert "unrecognized arguments: --whisper-device cpu" in result.stderr
