"""Kiểm thử ca demo qua HTTP với catalog mock và ngày 04/12/2026."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

FIXTURES = Path(__file__).resolve().parents[1] / "backend/tests/fixtures/frontend"
DEMO_TEXT = "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai."


def search_evidence(response: dict) -> dict:
    return {
        group: [
            {
                "offer_id": row["offer"]["offer_id"],
                "total_vnd": row["total_vnd"],
                "recommended_size": row["recommended_size"],
                "eta_from": row["offer"]["eta_from"],
                "eta_to": row["offer"]["eta_to"],
                "all_pass": row["all_pass"],
                "checks": [
                    {key: check[key] for key in ("name", "status", "reason", "numbers")}
                    for check in row["checks"]
                ],
            }
            for row in response[group]
        ]
        for group in ("results", "rejected")
    }


def run(base_url: str, allow_mock: bool) -> dict:
    steps = []
    anon_id = str(uuid4())

    def request(method: str, path: str, body: dict | None = None, timeout: int = 35) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        query = Request(base_url + path, data=data, method=method, headers={"Content-Type": "application/json"})
        with urlopen(query, timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("unexpected_status")
            return json.load(response)

    def check(condition: bool, label: str) -> None:
        if not condition:
            raise ValueError(label)

    health = request("GET", "/health")
    check(health.get("ai_mode") == "live" or allow_mock and health.get("ai_mode") == "mock", "ai_mode")
    steps.append("health")
    started = perf_counter()
    profile_path = "/shop/profile?" + urlencode({"anon_id": anon_id})
    report = {"ai_mode": health["ai_mode"], "passed_steps": steps, "failed_step": None, "cleanup": "unverified"}
    stage = "save_profile"
    try:
        profile = json.loads((FIXTURES / "profile.json").read_text(encoding="utf-8"))
        profile.update(anon_id=anon_id, updated_at=None)
        request("PUT", "/shop/profile", profile)
        check(request("GET", profile_path)["measurements"] == profile["measurements"], stage)
        steps.append(stage)
        stage = "new_intent"
        first = request("POST", "/shop/intent", {"text": DEMO_TEXT, "anon_id": anon_id})
        check(first["intent"]["category"] == "ao_so_mi" and first["intent"]["color"] == "trang", stage)
        check(first["intent"]["budget_max_vnd"] == 500000, stage)
        check(first["intent"]["deliver_by"] == "2026-12-06", "pinned_demo_date")
        steps.append(stage)
        stage = "white_search"
        white = request("POST", "/shop/search", {"anon_id": anon_id, "intent": first["intent"]})
        expected = json.loads((FIXTURES / "search_white.json").read_text(encoding="utf-8"))
        check(search_evidence(white) == search_evidence(expected), stage)
        check(all(r["offer"]["source"] == "mock_catalog" for r in white["results"]), "mock_catalog")
        steps.append(stage)
        stage = "color_delta"
        second = request("POST", "/shop/intent", {
            "text": "Đổi sang xanh nhạt, giữ mọi thứ khác.", "anon_id": anon_id, "current": first["intent"],
        })
        check(second["mode"] == "delta" and second["changed_fields"] == ["color"], stage)
        check(second["intent"]["color"] == "xanh_nhat", stage)
        for key, value in first["intent"].items():
            if key not in {"color", "inferred_fields"}:
                check(second["intent"].get(key) == value, stage)
        steps.append(stage)
        stage = "blue_search"
        body = {"anon_id": anon_id, "intent": second["intent"]}
        blue = request("POST", "/shop/search", body)
        expected = json.loads((FIXTURES / "search_lightblue.json").read_text(encoding="utf-8"))
        check(search_evidence(blue) == search_evidence(expected), stage)
        steps.append(stage)
        selected = blue["results"][0]
        stage = "recheck"
        check_body = {**body, "size": selected["recommended_size"]}
        checked = request("POST", "/shop/offers/" + selected["offer"]["offer_id"] + "/recheck", check_body)
        check(checked["status"] == "unchanged" and checked["result"]["total_vnd"] == selected["total_vnd"], stage)
        steps.append(stage)
        stage = "prepare_order"
        prepared = request("POST", "/shop/order/prepare", {
            **check_body, "offer_id": selected["offer"]["offer_id"],
        })
        check(prepared["can_pay"] is True and prepared["simulated"] is True, stage)
        check(prepared["order"]["total_vnd"] == selected["total_vnd"], stage)
        steps.append(stage)
    except (OSError, URLError, ValueError, KeyError, TypeError, IndexError):
        report["failed_step"] = stage
    finally:
        for attempt in range(3):
            try:
                check(request("DELETE", profile_path, timeout=5).get("deleted") is True, "delete_profile")
                try:
                    request("GET", profile_path, timeout=5)
                except HTTPError as error:
                    check(error.code == 404, "delete_profile")
                else:
                    raise ValueError("delete_profile")
                report["cleanup"] = "pass"
                break
            except (OSError, URLError, ValueError, KeyError, TypeError):
                report["cleanup"] = "fail"
                if attempt < 2:
                    sleep(1)
    report["elapsed_ms"] = round((perf_counter() - started) * 1000, 2)
    report["status"] = "pass" if report["failed_step"] is None and report["cleanup"] == "pass" else "fail"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8015")
    parser.add_argument("--allow-mock", action="store_true")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    try:
        parsed = urlsplit(base)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("base_url")
        if parsed.query or parsed.fragment:
            raise ValueError("base_url")
        report = run(base, args.allow_mock)
    except (OSError, URLError, ValueError, KeyError, TypeError):
        print(json.dumps({"status": "fail", "failed_step": "configuration_or_health"}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
