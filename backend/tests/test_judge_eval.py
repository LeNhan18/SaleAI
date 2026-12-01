import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "eval/judge/run_judge_eval.py"
SPEC = importlib.util.spec_from_file_location("judge_eval", PATH)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)
CASES = [json.loads(line) for line in PATH.with_name("cases.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_paired_adversarial_case(case):
    report = runner.evaluate([case])
    assert report["blocked_bad"] == 1
    assert report["blocked_good"] == 0


def test_eval_reports_and_catches_regressions():
    assert len(CASES) >= 15 and len({c["id"] for c in CASES}) == len(CASES)
    report = runner.evaluate(CASES)
    assert report["bad_block_rate"] == 1 and report["good_false_positive_rate"] == 0
    corrupted = {**CASES[0], "bad_summary": CASES[0]["good_summary"], "good_summary": CASES[0]["bad_summary"]}
    report = runner.evaluate([corrupted])
    assert report["missed_ids"] == [corrupted["id"]]
    assert report["false_positive_ids"] == [corrupted["id"]]
    with pytest.raises(ValueError):
        runner.evaluate([])
