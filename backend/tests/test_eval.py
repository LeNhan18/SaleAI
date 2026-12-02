import importlib.util
import json
from pathlib import Path

import pytest

from saleai.schemas.shop import ShoppingIntent

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("intent_eval", ROOT / "eval/run_intent_eval.py")
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def test_eval_dataset_valid_and_diverse():
    cases = [json.loads(line) for line in (ROOT / "eval/intent/cases.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(cases) >= 30 and len({c["id"] for c in cases}) == len(cases)
    assert all(c["text"] and isinstance(c["expect"], dict) for c in cases)
    for case in cases:
        if case.get("current"):
            ShoppingIntent.model_validate(case["current"])
    assert {"color", "budget_max_vnd", "deadline", "material_avoid", "profile_mode", "save_profile"} <= {
        field for case in cases for field in case.get("expect_changed", [])
    }


def test_eval_counts_fields_delta_preservation_and_errors():
    current = ShoppingIntent(category="ao_so_mi", color="trang", budget_max_vnd=500000).model_dump(mode="json")
    cases = [
        {"id": "ok", "text": "test", "current": current, "expect": {"color": "den"}, "expect_changed": ["color"]},
        {"id": "forgot", "text": "test", "current": current, "expect": {"color": "den"}, "expect_changed": ["color"]},
        {
            "id": "error",
            "text": "test",
            "current": None,
            "expect": {"category": None, "needs_clarification": ["category"]},
        },
    ]
    output = iter(
        [
            {"mode": "delta", "intent": {**current, "color": "den"}, "changed_fields": ["color"]},
            {
                "mode": "delta",
                "intent": {**current, "color": "den", "budget_max_vnd": 100},
                "changed_fields": ["color"],
            },
        ]
    )

    def transport(body):
        try:
            return next(output)
        except StopIteration:
            raise OSError("offline") from None

    report = runner.evaluate(cases, transport)
    assert report["field_accuracy"]["color"]["accuracy"] == 1
    assert report["field_accuracy"]["category"]["accuracy"] == 0
    assert report["delta_only_changed"] == {"correct": 1, "total": 2, "accuracy": 0.5}
    assert report["needs_clarification_errors"] == 1 and report["request_errors"] == 1
    assert report["failed_ids"] == ["forgot", "error"]
    assert report["failed_checks"] == {"forgot": ["delta_only_changed"], "error": ["category", "needs_clarification"]}
    assert runner.percentile([10, 20, 30, 40], 0.5) == 25
    assert runner.percentile([10, 20, 30, 40], 0.9) == 37
    assert runner.lookup({"intent": {"deadline": {"weekday": 0}}}, "deadline.weekday") == 0
    with pytest.raises(ValueError):
        runner.evaluate([], transport)


def test_runner_refuses_mock_without_explicit_smoke_flag(monkeypatch):
    from io import BytesIO

    calls = []

    def fake_open(request, **kwargs):
        calls.append(request.full_url)
        return BytesIO(b'{"status":"ok","ai_mode":"mock"}')

    monkeypatch.setattr(runner, "urlopen", fake_open)
    monkeypatch.setattr(runner.sys, "argv", ["run_intent_eval.py"])
    assert runner.main() == 2
    assert calls == ["http://localhost:8000/health"]


def test_eval_missing_null_field_and_inferred_metadata_cannot_pass():
    report = runner.evaluate(
        [{"id": "missing", "text": "test", "expect": {"category": None}}],
        lambda body: {"mode": "new"},
    )
    assert report["field_accuracy"]["category"]["accuracy"] == 0
    current = ShoppingIntent(category="ao_so_mi", color="trang", inferred_fields=["category", "color"]).model_dump()
    case = {"current": current, "expect": {"color": "den"}, "expect_changed": ["color"]}
    response = {
        "mode": "delta",
        "intent": {**current, "color": "den", "inferred_fields": []},
        "changed_fields": ["color"],
    }
    assert not runner.delta_preserved(case, response)
    response["intent"]["inferred_fields"] = ["category"]
    assert runner.delta_preserved(case, response)
