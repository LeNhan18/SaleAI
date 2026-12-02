"""Chạy các guard của workflow bằng dữ liệu tổng hợp, không SSH hoặc deploy."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/deploy.yml"
GIT_BASH = Path("C:/Program Files/Git/bin/bash.exe")


def workflow() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def section(start: str, end: str) -> str:
    return "\n".join(line[10:] for line in workflow().split(start, 1)[1].split(end, 1)[0].splitlines())


def bash(
    script: str, values: dict[str, str], *, cwd: Path | None = None, syntax_only: bool = False,
) -> subprocess.CompletedProcess:
    executable = str(GIT_BASH) if sys.platform == "win32" and GIT_BASH.exists() else shutil.which("bash")
    if not executable:
        pytest.skip("Bash is required to test the deployment shell guards")
    return subprocess.run(
        [executable, "--noprofile", "--norc", *(["-n"] if syntax_only else []), "-c", script], input=None,
        env={**os.environ, **values}, cwd=cwd, capture_output=True, text=True, timeout=30,
    )


def test_workflow_shell_blocks_and_remote_script_parse_without_execution():
    blocks = re.findall(r"(?m)^        run: \|\n((?:^          .*\n|^\n)+)", workflow())
    assert blocks
    scripts = ["\n".join(line[10:] for line in block.splitlines()) for block in blocks]
    scripts.append(section('cat <<\'DEPLOY_EOF\' > "$STAGE_LOCAL/deploy.sh"', "\n          DEPLOY_EOF"))
    for script in scripts:
        result = bash(script, {}, syntax_only=True)
        assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("updates,success", [
    ({}, True),
    ({"AI_MODE": "mock", "SALEAI_CATALOG": "mock", "NEXT_PUBLIC_USE_MOCKS": "1"}, True),
    ({"AI_MODE": ""}, False),
    ({"SALEAI_CATALOG": ""}, False),
    ({"AI_MODE": "invalid"}, False),
    ({"LLM_BASE_URL": ""}, False),
    ({"LLM_MODEL_NAME": ""}, False),
    ({"NEXT_PUBLIC_USE_MOCKS": "1"}, False),
    ({"AI_MODE": "mock", "SALEAI_CATALOG": "live", "NEXT_PUBLIC_USE_MOCKS": "1"}, False),
    ({"NEXT_PUBLIC_USE_MOCKS": "true"}, False),
])
def test_preflight_rejects_missing_modes_and_hidden_live_backend(updates, success):
    values = {
        "AI_MODE": "live", "SALEAI_CATALOG": "live", "NEXT_PUBLIC_USE_MOCKS": "0",
        "LLM_BASE_URL": "http://100.64.0.1:8000/v1", "LLM_MODEL_NAME": "synthetic-model",
    }
    code = section("# Validate configuration before", "# End configuration validation.")
    # The first marker is inside a comment; drop the rest of that comment line.
    code = code.split("\n", 1)[1]
    result = bash("set -euo pipefail\n" + code, {**values, **updates})
    assert (result.returncode == 0) is success
    assert "synthetic-model" not in result.stdout + result.stderr


@pytest.mark.parametrize("value", [
    "synthetic", "quote's value", "$(printf injected) `printf injected` $HOME", "space and \\ slash", "",
])
def test_environment_bundle_roundtrips_literal_values_without_execution(tmp_path, value):
    code = "write_kv() {" + section("write_kv() {", "# Derive sensible defaults")
    target = tmp_path / "settings.sh"
    script = (
        "set -euo pipefail\n" + code
        + '\n: > "$OUTPUT"\nwrite_kv "$OUTPUT" TEST_VALUE "$TEST_VALUE"\n'
        + 'unset TEST_VALUE\nsource "$OUTPUT"\nprintf "%s" "${TEST_VALUE:-}"\n'
    )
    result = bash(script, {"OUTPUT": target.as_posix(), "TEST_VALUE": value})
    assert result.returncode == 0, result.stderr
    assert result.stdout == value


@pytest.mark.parametrize("value", ["synthetic-secret\nSECOND=bad", "synthetic-secret\rbad"])
def test_environment_bundle_rejects_multiline_values_without_logging_them(tmp_path, value):
    code = "write_kv() {" + section("write_kv() {", "# Derive sensible defaults")
    result = bash(
        'set -euo pipefail\n' + code + '\nwrite_kv "$OUTPUT" TEST_VALUE "$TEST_VALUE"',
        {"OUTPUT": (tmp_path / "settings.sh").as_posix(), "TEST_VALUE": value},
    )
    assert result.returncode != 0
    assert "single line" in result.stdout and "synthetic-secret" not in result.stdout + result.stderr


@pytest.mark.parametrize("payload,expected,success", [
    ({"status": "ok", "ai_mode": "live"}, "live", True),
    ({"status": "ok", "ai_mode": "mock"}, "mock", True),
    ({"status": "ok", "ai_mode": "mock"}, "live", False),
    ({"status": "bad", "ai_mode": "live"}, "live", False),
    ({"status": "ok"}, "live", False),
    ({}, "live", False),
])
def test_health_gate_requires_the_configured_ai_mode(payload, expected, success):
    code = re.search(r"-c '(import json,sys;[^']+)'", workflow()).group(1)
    result = subprocess.run(
        [sys.executable, "-c", code, expected], input=json.dumps(payload), text=True,
        capture_output=True, timeout=5,
    )
    assert (result.returncode == 0) is success


def test_deploy_pins_tested_commit_for_first_install_and_existing_checkout(tmp_path):
    if not shutil.which("git"):
        pytest.skip("Git is required for the checkout regression test")
    source = tmp_path / "origin"
    target = tmp_path / "app"
    source.mkdir()
    assert source.resolve().is_relative_to(tmp_path.resolve())
    assert target.resolve().is_relative_to(tmp_path.resolve())
    git_env = {
        **os.environ, "GIT_CONFIG_GLOBAL": (tmp_path / "gitconfig").as_posix(), "GIT_CONFIG_NOSYSTEM": "1",
    }

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=source, env=git_env, capture_output=True, text=True, timeout=15, check=True,
        ).stdout.strip()

    git("init", "-b", "main")
    git("config", "user.name", "Synthetic CI")
    git("config", "user.email", "ci@example.invalid")
    (source / "version.txt").write_text("tested", encoding="utf-8")
    git("add", "version.txt")
    git("-c", "commit.gpgsign=false", "commit", "-m", "tested")
    tested = git("rev-parse", "HEAD")
    (source / "version.txt").write_text("newer untested", encoding="utf-8")
    git("add", "version.txt")
    git("-c", "commit.gpgsign=false", "commit", "-m", "newer")
    code = 'if [ ! -d "$APP_DIR/.git" ]; then' + section(
        'if [ ! -d "$APP_DIR/.git" ]; then', "unset GH_PAT || true",
    )
    values = {
        **git_env, "APP_DIR": target.as_posix(), "REPO_URL": source.as_posix(), "DEPLOY_SHA": tested,
    }
    for _ in range(2):
        result = bash('set -euo pipefail\nrun_git() { git "$@"; }\n' + code, values, cwd=tmp_path)
        assert result.returncode == 0, result.stderr
        assert (target / "version.txt").read_text(encoding="utf-8") == "tested"
