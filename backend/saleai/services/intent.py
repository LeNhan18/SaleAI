from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import ValidationError

from saleai.ai import llm_client
from saleai.ai.errors import AIUnavailable
from saleai.ai.intent_schema import ParsedOutput
from saleai.config import Settings, today
from saleai.core.intent import response
from saleai.schemas.shop import IntentDelta, IntentRequest, IntentResponse, Profile, ShoppingIntent

DEMO_TEXT = "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai."


def _normalize(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text.casefold(), flags=re.UNICODE).strip()


def _mock(text: str) -> ShoppingIntent | IntentDelta:
    key = _normalize(text)
    if key in {_normalize(DEMO_TEXT), "tìm áo phỏng vấn dưới 500 nghìn cả ship nhận trước thứ hai"}:
        return ShoppingIntent(
            category="ao_so_mi",
            occasion="phong_van",
            keywords=["công sở"],
            color="trang",
            budget_max_vnd=500000,
            deadline={"kind": "weekday", "weekday": 0},
            inferred_fields=["category", "color"],
        )
    table = {
        "đổi sang xanh nhạt giữ mọi thứ khác": {"color": "xanh_nhat"},
        "đổi sang xanh nhạt": {"color": "xanh_nhat"},
        "lần này mua cho em tôi": {"profile_mode": "temp"},
        "lưu số đo này": {"save_profile": True},
    }
    if key in table:
        return IntentDelta(set=table[key])
    return ShoppingIntent()


def parse(request: IntentRequest, profile: Profile | None, config: Settings) -> IntentResponse:
    if config.ai_mode == "mock":
        value = _mock(request.text)
        if isinstance(value, IntentDelta) and request.current is None:
            value = ShoppingIntent.model_validate(value.set)
        return response(value, request.current, profile, today())
    system = (Path(__file__).resolve().parents[1] / "prompts/intent.md").read_text(encoding="utf-8")
    current = request.current.model_dump(mode="json", exclude={"deliver_by"}) if request.current else None
    user = json.dumps({"text": request.text, "current": current}, ensure_ascii=False)
    for _ in range(2):
        try:
            output = ParsedOutput.model_validate(
                llm_client.chat_json(system, user, json_schema=ParsedOutput.model_json_schema())
            )
            value = (
                output.delta if output.mode == "delta" else ShoppingIntent.model_validate(output.intent.model_dump())
            )
            return response(value, request.current, profile, today())
        except (ValidationError, ValueError, AIUnavailable):
            continue
    raise AIUnavailable("Chưa hiểu được yêu cầu; bạn nói lại ngắn hơn nhé.")
