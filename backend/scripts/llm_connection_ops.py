"""Chẩn đoán LLM và đường hầm SSH cố định cho SaleAI; không đọc file env."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import selectors
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DIRECT_URL = "http://100.79.95.2:8000/v1"
LOCAL_URL = "http://127.0.0.1:18080/v1"
MODEL = "qwen3.5-9b"
ROOT = Path("/etc/saleai/llm-tunnel")
UNIT = Path("/etc/systemd/system/saleai-llm-tunnel.service")
SERVICE = "saleai-llm-tunnel.service"
MARKER = "# Managed by SaleAI llm_connection_ops.py\n"
BODY_LIMIT = 65_536
RELAY_BYTES = 2 * 1024 * 1024
RELAY_SECONDS = 45


class OpsError(RuntimeError):
    """Thông báo cố định, không kèm stderr, nội dung LLM hoặc vật liệu khóa."""


def emit(value: dict) -> None:
    sys.stdout.write(json.dumps(value, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def command(args: list[str], timeout: float = 15) -> str:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=True)
    except (OSError, subprocess.SubprocessError):
        raise OpsError("System command failed; inspect service state without exposing credentials") from None
    return result.stdout.strip()


def require_root() -> None:
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        raise OpsError("This operation requires root")


def checked_file(path: Path) -> bool:
    try:
        item = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(item.st_mode) or item.st_uid != 0 or item.st_nlink != 1:
        raise OpsError("Refusing an unsafe managed file")
    return True


def secure_directory() -> None:
    for parent in (ROOT.parent, ROOT):
        if parent.is_symlink():
            raise OpsError("Refusing a symbolic link in the managed directory")
        parent.mkdir(mode=0o700, parents=False, exist_ok=True)
        item = parent.lstat()
        if not stat.S_ISDIR(item.st_mode) or item.st_uid != 0 or item.st_mode & 0o022:
            raise OpsError("Managed directory must be owned by root and not writable by others")
    ROOT.chmod(0o700)


def write_managed(path: Path, content: str, mode: int) -> None:
    checked_file(path)
    temporary = path.with_name(path.name + ".saleai-new")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    except OSError:
        raise OpsError("Cannot create a safe temporary managed file") from None
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        path.chmod(mode)
    finally:
        temporary.unlink(missing_ok=True)


def public_key() -> str:
    key = ROOT / "id_ed25519"
    if not checked_file(key):
        raise OpsError("Prepare the dedicated tunnel key first")
    key.chmod(0o600)
    value = " ".join(command(["ssh-keygen", "-y", "-f", str(key)]).split()[:2])
    if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/]+={0,2}", value):
        raise OpsError("Dedicated public key has an unexpected format")
    return value


def prepare_tunnel() -> None:
    require_root()
    secure_directory()
    key = ROOT / "id_ed25519"
    if not checked_file(key):
        if (ROOT / "id_ed25519.pub").exists():
            raise OpsError("Public key exists without its private key; refusing to replace it")
        command(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "saleai-llm-tunnel", "-f", str(key)])
    value = public_key()
    sys.stdout.write("SALEAI_LLM_PUBLIC_KEY=" + value + "\n")
    sys.stdout.flush()


def validate_host_key(value: str) -> str:
    fields = value.strip().split()
    if len(fields) != 3 or fields[0] != "[103.9.79.180]:2227" or "\n" in value or "\r" in value:
        raise OpsError("Supply exactly one pinned host key for [103.9.79.180]:2227")
    if fields[1] not in {"ssh-ed25519", "ecdsa-sha2-nistp256", "ssh-rsa"}:
        raise OpsError("Unsupported pinned host key type")
    try:
        raw = base64.b64decode(fields[2], validate=True)
        length = int.from_bytes(raw[:4], "big")
        valid = 0 < length <= 64 and raw[4:4 + length].decode("ascii") == fields[1]
    except (ValueError, UnicodeError):
        valid = False
    if not valid or not 32 <= len(raw) <= 16_384:
        raise OpsError("Invalid pinned host key")
    return " ".join(fields) + "\n"


def unit_content() -> str:
    return MARKER + f"""[Unit]
Description=SaleAI private LLM SSH tunnel
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=root
ExecStart=/usr/bin/python3 {ROOT}/relay.py serve
Restart=on-failure
RestartSec=5
KillMode=control-group
TimeoutStopSec=10
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6

[Install]
WantedBy=multi-user.target
"""


def relay_command() -> list[str]:
    return [
        "/usr/bin/ssh", "-F", "/dev/null", "-T", "-i", str(ROOT / "id_ed25519"), "-p", "2227",
        "-o", "BatchMode=yes", "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no",
        "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=yes",
        "-o", f"UserKnownHostsFile={ROOT}/known_hosts", "-o", "GlobalKnownHostsFile=/dev/null",
        "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15",
        "-o", "ServerAliveCountMax=2", "-o", "ClearAllForwardings=yes", "nhan-ai@103.9.79.180",
    ]


def relay_connection(connection: socket.socket, stop: threading.Event) -> None:
    child = None
    try:
        child = subprocess.Popen(
            relay_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        assert child.stdin is not None and child.stdout is not None
        connection.setblocking(False)
        for pipe in (child.stdin, child.stdout):
            os.set_blocking(pipe.fileno(), False)
        to_ssh, to_client = bytearray(), bytearray()
        client_open = ssh_open = True
        total, deadline = 0, time.monotonic() + RELAY_SECONDS
        response_prefix, response_read, response_expected = bytearray(), 0, None
        with selectors.DefaultSelector() as selector:
            while not stop.is_set() and time.monotonic() < deadline:
                for key in list(selector.get_map().values()):
                    selector.unregister(key.fileobj)
                client_events = (selectors.EVENT_READ if client_open and len(to_ssh) < BODY_LIMIT else 0)
                if to_client:
                    client_events |= selectors.EVENT_WRITE
                if client_events:
                    selector.register(connection, client_events, "client")
                if ssh_open and len(to_client) < BODY_LIMIT:
                    selector.register(child.stdout, selectors.EVENT_READ, "ssh_out")
                if to_ssh and not child.stdin.closed:
                    selector.register(child.stdin, selectors.EVENT_WRITE, "ssh_in")
                if not selector.get_map():
                    break
                for key, mask in selector.select(timeout=min(0.25, max(0, deadline - time.monotonic()))):
                    if key.data == "client":
                        if mask & selectors.EVENT_READ:
                            data = connection.recv(16_384)
                            client_open = bool(data)
                            to_ssh.extend(data)
                            total += len(data)
                        if mask & selectors.EVENT_WRITE and to_client:
                            sent = connection.send(to_client)
                            del to_client[:sent]
                    elif key.data == "ssh_out":
                        data = os.read(child.stdout.fileno(), 16_384)
                        ssh_open = bool(data)
                        to_client.extend(data)
                        total += len(data)
                        response_read += len(data)
                        if response_expected is None and len(response_prefix) < BODY_LIMIT:
                            response_prefix.extend(data[:BODY_LIMIT - len(response_prefix)])
                            boundary = response_prefix.find(b"\r\n\r\n")
                            if boundary >= 0:
                                headers = bytes(response_prefix[:boundary]).lower()
                                length = re.search(rb"\r\ncontent-length:\s*(\d+)\s*(?:\r\n|$)", headers)
                                if length is not None and b"\r\ntransfer-encoding:" not in headers:
                                    response_expected = boundary + 4 + int(length[1])
                    else:
                        sent = os.write(child.stdin.fileno(), to_ssh)
                        del to_ssh[:sent]
                    if total > RELAY_BYTES:
                        return
                if not client_open and not to_ssh and not child.stdin.closed:
                    child.stdin.close()
                if (not client_open and not to_ssh and not to_client and response_expected is not None
                        and response_read >= response_expected):
                    break  # A fully closed HTTP client must not hold a keepalive SSH worker.
                if not ssh_open and not to_client:
                    break
    except (OSError, ValueError):
        pass  # Connection/transport failures never log payloads, headers or remote stderr.
    finally:
        connection.close()
        if child is not None:
            for pipe in (child.stdin, child.stdout):
                if pipe is not None:
                    pipe.close()
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)


def serve_relay() -> None:
    require_root()
    stop, slots = threading.Event(), threading.BoundedSemaphore(4)
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    def worker(connection: socket.socket) -> None:
        try:
            relay_connection(connection, stop)
        finally:
            slots.release()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener, ThreadPoolExecutor(max_workers=4) as pool:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 18080))
        listener.listen(8)
        listener.settimeout(0.5)
        while not stop.is_set():
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                continue
            if slots.acquire(blocking=False):
                pool.submit(worker, connection)
            else:
                connection.close()


def check_port(existing_unit: bool) -> None:
    listeners = command(["ss", "-H", "-lntp", "sport", "=", ":18080"])
    if not listeners:
        return
    if not existing_unit:
        raise OpsError("Local port 18080 is already occupied; refusing to disturb another service")
    pid = command(["systemctl", "show", SERVICE, "--property=MainPID", "--value"])
    if not pid.isdecimal() or int(pid) <= 0:
        raise OpsError("Local port 18080 is not owned by the managed tunnel")
    for line in listeners.splitlines():
        fields = line.split()
        pids = re.findall(r"\bpid=(\d+)", line)
        if len(fields) < 4 or fields[3] != "127.0.0.1:18080" or not pids or set(pids) != {pid}:
            raise OpsError("Local port 18080 is not exclusively owned by the managed tunnel")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username
                 and not parsed.password and not parsed.query and not parsed.fragment
                 and parsed.path.rstrip("/") == "/v1" and parsed.port != 0)
    except ValueError:
        valid = False
    if not valid or any(ord(c) < 33 for c in value):
        raise OpsError("Invalid LLM base URL")
    return value.rstrip("/")


def probe_once(base_url: str, model: str) -> dict:
    base_url = validate_url(base_url)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    results: dict = {"ok": False}
    for name, path, body in [
        ("models", "/models", None),
        ("completion", "/chat/completions", {
            "model": model, "messages": [{"role": "user", "content": "Reply OK"}],
            "max_tokens": 8, "temperature": 0, "chat_template_kwargs": {"enable_thinking": False},
        }),
    ]:
        started = time.monotonic()
        payload = json.dumps(body).encode() if body is not None else None
        request = Request(base_url + path, data=payload, headers={"Content-Type": "application/json"})
        try:
            with opener.open(request, timeout=4) as response:
                raw = response.read(BODY_LIMIT + 1)
                results[name + "_status"] = response.status
            if len(raw) > BODY_LIMIT:
                return {**results, "error": "response_too_large"}
            data = json.loads(raw)
            if not isinstance(data, dict):
                return {**results, "error": "invalid_response"}
            if name == "models":
                if not any(row.get("id") == model for row in data.get("data", []) if isinstance(row, dict)):
                    return {**results, "error": "model_not_listed"}
            else:
                content = data["choices"][0]["message"]["content"]
                if not isinstance(content, str) or not content.strip():
                    return {**results, "error": "invalid_completion"}
        except HTTPError as exc:
            results[name + "_status"] = exc.code
            exc.close()
            return {**results, "error": "http_error"}
        except (OSError, URLError, ValueError, KeyError, IndexError, TypeError):
            return {**results, "error": "connection_or_response_error"}
        results[name + "_ms"] = round((time.monotonic() - started) * 1000)
    return {**results, "ok": True}


def bounded_probe(base_url: str, model: str, timeout: float = 12) -> dict:
    # A separate process makes the deadline absolute, including headers and slow body reads.
    try:
        raw = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "_probe", "--base-url", base_url, "--model", model],
            capture_output=True, text=True, timeout=timeout, check=True,
        ).stdout
        result = json.loads(raw)
        if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
            raise ValueError
        return result
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"ok": False, "error": "probe_failed_or_timed_out"}


def start_tunnel(host_key: str, model: str) -> None:
    require_root()
    secure_directory()
    public_key()
    pinned = validate_host_key(host_key)
    exists = checked_file(UNIT)
    if exists and not UNIT.read_text(encoding="utf-8").startswith(MARKER):
        raise OpsError("Refusing to replace an unmanaged systemd service")
    check_port(exists)
    write_managed(ROOT / "known_hosts", pinned, 0o600)
    relay, source = ROOT / "relay.py", Path(__file__).read_text(encoding="utf-8")
    relay_changed = not checked_file(relay) or relay.read_text(encoding="utf-8") != source
    write_managed(relay, source, 0o600)
    desired = unit_content()
    changed = not exists or UNIT.read_text(encoding="utf-8") != desired
    if changed:
        write_managed(UNIT, desired, 0o644)
    command(["systemctl", "daemon-reload"])
    command(["systemctl", "enable", SERVICE])
    command(["systemctl", "restart" if changed or relay_changed else "start", SERVICE])
    deadline = time.monotonic() + 40
    while (remaining := deadline - time.monotonic()) > 0:
        result = bounded_probe(LOCAL_URL, model, timeout=min(12, remaining))
        if result["ok"]:
            emit({"operation": "start-tunnel", **result})
            return
        time.sleep(min(1, max(0, deadline - time.monotonic())))
    raise OpsError("Tunnel is installed but local LLM inference did not succeed; verify the dedicated public key")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["diagnose", "prepare-tunnel", "start-tunnel", "serve", "_probe"])
    parser.add_argument("--base-url", default=DIRECT_URL)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--host-key", default="")
    args = parser.parse_args()
    try:
        if args.operation == "prepare-tunnel":
            prepare_tunnel()
        elif args.operation == "start-tunnel":
            start_tunnel(args.host_key, args.model)
        elif args.operation == "_probe":
            emit(probe_once(args.base_url, args.model))
        elif args.operation == "serve":
            serve_relay()
        else:
            result = bounded_probe(validate_url(args.base_url), args.model)
            emit({"operation": "diagnose", **result})
            return 0 if result["ok"] else 1
    except OpsError as exc:
        emit({"ok": False, "error": str(exc)})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
