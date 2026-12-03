"""Chấm API intent; mặc định chỉ chạy khi health xác nhận AI_MODE=live."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
MISSING = object()


def lookup(response: dict, key: str) -> object:
    value = response if key in {"mode", "needs_clarification", "changed_fields"} else response.get("intent", {})
    for part in key.split("."):
        if not isinstance(value, dict) or part not in value:
            return MISSING
        value = value[part]
    return value


def delta_preserved(case: dict, response: dict) -> bool:
    expected = case["expect_changed"]
    if sorted(response.get("changed_fields", [])) != sorted(expected):
        return False
    if response.get("mode") != "delta":
        return False
    inferred = case.get("expect", {}).get(
        "inferred_fields", [field for field in case["current"].get("inferred_fields", []) if field not in expected]
    )
    if response.get("intent", {}).get("inferred_fields", MISSING) != inferred:
        return False
    for key, value in case["current"].items():
        if key in expected or key == "inferred_fields" or (key == "deliver_by" and "deadline" in expected):
            continue
        if response.get("intent", {}).get(key, MISSING) != value:
            return False
    return True


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower), 2)


def evaluate(cases: list[dict], transport: Callable[[dict], dict]) -> dict:
    if not cases:
        raise ValueError("Bộ ca eval trống.")
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    latencies = []
    failures: dict[str, list[str]] = {}
    delta_correct = delta_total = clarification_errors = request_errors = 0
    for case in cases:
        started = perf_counter()
        try:
            response = transport({"text": case["text"], "current": case.get("current"), "anon_id": None})
        except (URLError, OSError, ValueError, KeyError, TypeError):
            response = {}
            request_errors += 1
        latencies.append((perf_counter() - started) * 1000)
        differences = []
        for field, wanted in case["expect"].items():
            correct = bool(response) and lookup(response, field) == wanted
            counts[field][0] += int(correct)
            counts[field][1] += 1
            if not correct:
                differences.append(field)
            if field == "needs_clarification" and not correct:
                clarification_errors += 1
        if case.get("current") is not None and "expect_changed" in case:
            delta_total += 1
            correct = delta_preserved(case, response)
            delta_correct += int(correct)
            if not correct:
                differences.append("delta_only_changed")
        if differences:
            failures[case["id"]] = differences

    def ratio(correct: int, total: int) -> dict:
        return {"correct": correct, "total": total, "accuracy": round(correct / total, 4) if total else None}

    return {
        "cases": len(cases),
        "request_errors": request_errors,
        "field_accuracy": {field: ratio(*values) for field, values in sorted(counts.items())},
        "delta_only_changed": ratio(delta_correct, delta_total),
        "needs_clarification_errors": clarification_errors,
        "latency_ms": {"p50": percentile(latencies, 0.5), "p90": percentile(latencies, 0.9)},
        "failed_ids": list(failures),
        "failed_checks": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--cases", type=Path, default=ROOT / "intent/cases.jsonl")
    parser.add_argument("--model-label", help="Mã model đã xác nhận trên máy chủ cho lần đo.")
    parser.add_argument("--prompt-version", help="Phiên bản prompt trên backend đang được đo.")
    parser.add_argument("--allow-mock", action="store_true", help="Chỉ smoke test, không đo độ chính xác model.")
    args = parser.parse_args()
    parts = urlsplit(args.base_url)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
    ):
        parser.error("URL API chưa hợp lệ.")
    base = args.base_url.rstrip("/")

    def http(path: str, body: dict | None = None) -> dict:
        request = Request(
            base + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=70) as response:
            payload = json.loads(response.read(1_000_001))
        if not isinstance(payload, dict):
            raise ValueError("API chưa trả JSON hợp lệ.")
        return payload

    try:
        health = http("/health")
        if health.get("ai_mode") != "live" and not args.allow_mock:
            sys.stderr.write("Eval model cần AI_MODE=live; dùng --allow-mock chỉ để smoke test.\n")
            return 2
        case_bytes = args.cases.read_bytes()
        cases = [json.loads(line) for line in case_bytes.decode("utf-8").splitlines() if line.strip()]
        report = evaluate(cases, lambda body: http("/shop/intent", body))
    except (OSError, ValueError, KeyError):
        sys.stderr.write("Chưa chạy được eval; kiểm tra API và bộ ca.\n")
        return 2
    now = datetime.now(timezone(timedelta(hours=7)))
    report.update({"ai_mode": health.get("ai_mode"), "evaluated_at": now.isoformat()})
    report["dataset"] = {"name": args.cases.name, "sha256": hashlib.sha256(case_bytes).hexdigest()}
    report["run_labels"] = {"model": args.model_label, "prompt_version": args.prompt_version}
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    output = results / f"intent-{now:%Y%m%d-%H%M%S-%f}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(json.dumps(report, ensure_ascii=True, indent=2) + "\n")
    return 1 if report["failed_ids"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
