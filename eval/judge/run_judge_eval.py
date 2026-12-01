"""Eval judge thuần, chỉ dữ liệu tổng hợp, không cần LLM/GPU."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from saleai.ai.judge import check


def evaluate(cases: list[dict]) -> dict:
    if not cases:
        raise ValueError("Bộ ca judge trống.")
    blocked = false_positives = 0
    missed_ids = []
    false_positive_ids = []
    for case in cases:
        kwargs = {"allowed_dates": set(case["dates"]), "allowed_amounts": set(case["amounts"])}
        bad = check(case["bad_summary"], set(case["numbers"]), set(case["sizes"]), **kwargs)
        good = check(case["good_summary"], set(case["numbers"]), set(case["sizes"]), **kwargs)
        blocked += bool(bad)
        false_positives += bool(good)
        if not bad:
            missed_ids.append(case["id"])
        if good:
            false_positive_ids.append(case["id"])
    return {
        "cases": len(cases),
        "blocked_bad": blocked,
        "bad_block_rate": blocked / len(cases),
        "blocked_good": false_positives,
        "good_false_positive_rate": false_positives / len(cases),
        "missed_ids": missed_ids,
        "false_positive_ids": false_positive_ids,
    }


def main() -> int:
    path = Path(__file__).with_name("cases.jsonl")
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    report = evaluate(cases)
    sys.stdout.write(json.dumps(report, indent=2) + "\n")
    return int(bool(report["missed_ids"] or report["false_positive_ids"]))


if __name__ == "__main__":
    raise SystemExit(main())
