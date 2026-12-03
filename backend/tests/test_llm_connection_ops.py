import base64
import importlib.util
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "llm_connection_ops.py"
spec = importlib.util.spec_from_file_location("llm_connection_ops", MODULE)
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)


def host_key():
    algorithm = b"ssh-ed25519"
    raw = struct.pack(">I", len(algorithm)) + algorithm + struct.pack(">I", 32) + b"x" * 32
    return "[103.9.79.180]:2227 ssh-ed25519 " + base64.b64encode(raw).decode()


def test_host_pin_rejects_other_hosts_multiple_lines_and_malformed_keys():
    assert ops.validate_host_key(host_key()) == host_key() + "\n"
    for value in [host_key().replace("103.9.79.180", "evil.example"), host_key() + "\n", "* ssh-ed25519 AAAA",
                  host_key() + "\n" + host_key(), host_key().replace("ssh-ed25519 ", "ssh-rsa ")]:
        with pytest.raises(ops.OpsError):
            ops.validate_host_key(value)


@pytest.mark.parametrize("url", ["file:///v1", "http://user:password@localhost/v1", "http://localhost/v1?q=x",
                                 "http://localhost/v1#x", "http://localhost:0/v1", "http://localhost/v1\n"])
def test_probe_refuses_ambiguous_urls(url):
    with pytest.raises(ops.OpsError):
        ops.validate_url(url)


def test_probe_process_has_hard_deadline_and_does_not_print_response(monkeypatch):
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(ops.subprocess, "run", run)
    assert ops.bounded_probe(ops.DIRECT_URL, ops.MODEL, timeout=3) == {
        "ok": False, "error": "probe_failed_or_timed_out",
    }
    assert calls[0][1]["timeout"] == 3
    assert calls[0][0][2] == "_probe"


def test_probe_sends_only_fixed_synthetic_prompt_and_reports_no_content(monkeypatch):
    requests = []

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, limit):
            assert limit == ops.BODY_LIMIT + 1
            if len(requests) == 1:
                return json.dumps({"data": [{"id": ops.MODEL}]}).encode()
            return b'{"choices":[{"message":{"content":"PRIVATE_OUTPUT"}}]}'

    def open_request(request, timeout):
        requests.append(request)
        assert timeout == 4
        return Response()

    monkeypatch.setattr(ops, "build_opener", lambda *_: SimpleNamespace(open=open_request))
    result = ops.probe_once(ops.DIRECT_URL, ops.MODEL)
    assert result["ok"]
    assert "PRIVATE_OUTPUT" not in json.dumps(result)
    assert json.loads(requests[1].data)["messages"] == [{"role": "user", "content": "Reply OK"}]


def test_oversized_or_missing_model_response_is_not_accepted(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, _):
            return b"x" * (ops.BODY_LIMIT + 1)

    monkeypatch.setattr(ops, "build_opener", lambda *_: SimpleNamespace(open=lambda *a, **k: Response()))
    assert ops.probe_once(ops.DIRECT_URL, ops.MODEL)["error"] == "response_too_large"


@pytest.mark.parametrize("content", ["", "  \n\t", None])
def test_empty_or_nontext_completion_does_not_prove_inference(monkeypatch, content):
    rows = [json.dumps({"data": [{"id": ops.MODEL}]}).encode(),
            json.dumps({"choices": [{"message": {"content": content}}]}).encode()]

    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, _):
            return rows.pop(0)

    monkeypatch.setattr(ops, "build_opener", lambda *_: SimpleNamespace(open=lambda *a, **k: Response()))
    assert ops.probe_once(ops.DIRECT_URL, ops.MODEL)["error"] == "invalid_completion"


def test_port_owned_by_other_process_is_never_stopped(monkeypatch):
    calls = []

    def command(args, **kwargs):
        calls.append(args)
        if args[0] == "ss":
            return 'LISTEN 0 128 127.0.0.1:18080 0.0.0.0:* users:(("other",pid=99,fd=3))'
        return "100"

    monkeypatch.setattr(ops, "command", command)
    with pytest.raises(ops.OpsError, match="another service"):
        ops.check_port(False)
    with pytest.raises(ops.OpsError, match="exclusively"):
        ops.check_port(True)
    assert not any("stop" in args or "kill" in args for args in calls)


def test_managed_port_cannot_listen_on_public_interface(monkeypatch):
    monkeypatch.setattr(ops, "command", lambda args, **kwargs: (
        'LISTEN 0 128 0.0.0.0:18080 0.0.0.0:* users:(("python3",pid=100,fd=3))'
        if args[0] == "ss" else "100"
    ))
    with pytest.raises(ops.OpsError, match="exclusively"):
        ops.check_port(True)


def test_transport_disables_forwarding_and_interactive_authentication(monkeypatch, tmp_path):
    monkeypatch.setattr(ops, "ROOT", tmp_path)
    command = ops.relay_command()
    assert "-N" not in command and "-L" not in command and "-R" not in command
    assert "ClearAllForwardings=yes" in command
    assert "StrictHostKeyChecking=yes" in command
    assert "PasswordAuthentication=no" in command and "KbdInteractiveAuthentication=no" in command
    assert command[-1] == "nhan-ai@103.9.79.180"
    assert "KillMode=control-group" in ops.unit_content()
    assert "ProtectSystem=strict" in ops.unit_content()


def test_root_is_required_before_provisioning(monkeypatch):
    monkeypatch.setattr(ops.os, "geteuid", lambda: 1000, raising=False)
    with pytest.raises(ops.OpsError, match="root"):
        ops.prepare_tunnel()


def managed_paths(monkeypatch, tmp_path):
    root = tmp_path / "keys"
    root.mkdir()
    unit = tmp_path / "tunnel.service"
    monkeypatch.setattr(ops, "ROOT", root)
    monkeypatch.setattr(ops, "UNIT", unit)
    monkeypatch.setattr(ops, "require_root", lambda: None)
    monkeypatch.setattr(ops, "secure_directory", lambda: None)
    monkeypatch.setattr(ops, "checked_file", lambda path: path.is_file())
    return root, unit


def test_key_provisioning_is_idempotent_and_only_emits_public_key(monkeypatch, tmp_path, capsys):
    root, _ = managed_paths(monkeypatch, tmp_path)
    calls = []

    def command(args, **kwargs):
        calls.append(args)
        (root / "id_ed25519").write_text("PRIVATE_KEY_MUST_NOT_BE_PRINTED", encoding="utf-8")
        return ""

    monkeypatch.setattr(ops, "command", command)
    monkeypatch.setattr(ops, "public_key", lambda: "ssh-ed25519 PUBLIC_KEY_ONLY")
    ops.prepare_tunnel()
    ops.prepare_tunnel()
    assert len(calls) == 1
    output = capsys.readouterr().out
    assert output == "SALEAI_LLM_PUBLIC_KEY=ssh-ed25519 PUBLIC_KEY_ONLY\n" * 2
    assert "PRIVATE_KEY" not in output


def test_start_refuses_unmanaged_service_without_overwriting_it(monkeypatch, tmp_path):
    _, unit = managed_paths(monkeypatch, tmp_path)
    unit.write_text("Existing unrelated service", encoding="utf-8")
    monkeypatch.setattr(ops, "public_key", lambda: "ssh-ed25519 public")
    with pytest.raises(ops.OpsError, match="unmanaged"):
        ops.start_tunnel(host_key(), ops.MODEL)
    assert unit.read_text() == "Existing unrelated service"


def test_start_installs_fixed_relay_and_only_succeeds_after_inference(monkeypatch, tmp_path, capsys):
    root, unit = managed_paths(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(ops, "public_key", lambda: "ssh-ed25519 public")
    monkeypatch.setattr(ops, "check_port", lambda existing: None)
    monkeypatch.setattr(ops, "write_managed", lambda path, text, mode: path.write_text(text, encoding="utf-8"))
    monkeypatch.setattr(ops, "command", lambda args, **kwargs: calls.append(args) or "")
    monkeypatch.setattr(ops, "bounded_probe", lambda *a, **k: {"ok": True, "completion_status": 200})
    ops.start_tunnel(host_key(), ops.MODEL)
    assert (root / "known_hosts").read_text() == host_key() + "\n"
    assert (root / "relay.py").read_text(encoding="utf-8") == MODULE.read_text(encoding="utf-8")
    assert unit.read_text().startswith(ops.MARKER)
    assert ["systemctl", "restart", ops.SERVICE] in calls
    assert json.loads(capsys.readouterr().out)["ok"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX selector support for SSH pipes")
@pytest.mark.parametrize("blocked", [False, True])
def test_relay_preserves_bytes_or_kills_blocked_child_at_deadline(monkeypatch, blocked):
    script = "import time; time.sleep(60)" if blocked else (
        "import sys; data=sys.stdin.buffer.read(); sys.stdout.buffer.write(data.upper()); sys.stdout.buffer.flush()"
    )
    monkeypatch.setattr(ops, "relay_command", lambda: [sys.executable, "-u", "-c", script])
    monkeypatch.setattr(ops, "RELAY_SECONDS", 0.2 if blocked else 3)
    children, original = [], subprocess.Popen

    def popen(*args, **kwargs):
        result = original(*args, **kwargs)
        children.append(result)
        return result

    monkeypatch.setattr(ops.subprocess, "Popen", popen)
    client, server = socket.socketpair()
    client.settimeout(3)
    worker = threading.Thread(target=ops.relay_connection, args=(server, threading.Event()))
    started = time.monotonic()
    worker.start()
    try:
        payload = b"x" * 200_000 if blocked else b"fixed synthetic request"
        client.sendall(payload)
        client.shutdown(socket.SHUT_WR)
        if not blocked:
            result = bytearray()
            while chunk := client.recv(16_384):
                result.extend(chunk)
            assert bytes(result) == payload.upper()
        worker.join(4)
        assert not worker.is_alive()
        assert children and all(child.poll() is not None for child in children)
        assert time.monotonic() - started < 4
    finally:
        client.close()


@pytest.mark.skipif(os.name == "nt", reason="POSIX selector support for SSH pipes")
def test_closed_http_client_releases_worker_even_when_remote_keeps_stdout_open(monkeypatch):
    script = (
        "import sys,time; sys.stdin.buffer.read1(16384); "
        "sys.stdout.buffer.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\n\\r\\nOK'); "
        "sys.stdout.buffer.flush(); time.sleep(60)"
    )
    monkeypatch.setattr(ops, "relay_command", lambda: [sys.executable, "-u", "-c", script])
    client, server = socket.socketpair()
    client.settimeout(3)
    worker = threading.Thread(target=ops.relay_connection, args=(server, threading.Event()))
    worker.start()
    try:
        client.sendall(b"GET / HTTP/1.1\r\nHost: test\r\n\r\n")
        reply = bytearray()
        while not reply.endswith(b"\r\n\r\nOK"):
            reply.extend(client.recv(4096))
        client.close()
        worker.join(3)
        assert not worker.is_alive()
    finally:
        client.close()


@pytest.mark.skipif(os.name == "nt", reason="POSIX ownership and file mode contract")
def test_safe_file_write_rejects_symlink_and_preserves_other_target(monkeypatch, tmp_path):
    # CI uses an unprivileged runner; use current uid as the simulated root owner.
    monkeypatch.setattr(ops.os, "geteuid", lambda: 0)
    target = tmp_path / "unrelated"
    target.write_text("keep", encoding="utf-8")
    link = tmp_path / "managed"
    link.symlink_to(target)
    with pytest.raises(ops.OpsError, match="unsafe"):
        ops.write_managed(link, "replace", 0o600)
    assert target.read_text() == "keep"
