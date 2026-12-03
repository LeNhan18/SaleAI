from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from time import monotonic

from pydantic import ValidationError

from saleai.adapters.woocommerce import COLORS, classify, normalize
from saleai.ai import llm_client
from saleai.ai.errors import AIRequestFailed, AIUnavailable
from saleai.ai.intent_schema import ParsedOutput
from saleai.config import Settings, today
from saleai.core.delta import apply
from saleai.core.intent import response
from saleai.core.transcript import normalize_transcript
from saleai.schemas.shop import IntentDelta, IntentRequest, IntentResponse, Profile, ShoppingIntent

DEMO_TEXT = "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai."
PRODUCT_NAMES = r"ao so mi|so mi|ao thun|ao phong(?! van\b)|ao polo|polo|quan tay|quan au|quan jeans?|tui xach|tui deo"
COLOR_NAMES = "|".join(sorted(COLORS, key=len, reverse=True))
COLOR_SPELLINGS = {
    "trang": "trắng", "den": "đen", "xanh nhat": "xanh nhạt", "xanh da troi": "xanh da trời",
    "xam": "xám", "xam dam": "xám đậm", "xam nhat": "xám nhạt", "hong": "hồng",
}
EXPLICIT_PRODUCT = re.compile(
    r"^(?:(?:toi muon (?:mua|tim)|tim(?: giup toi)?|xem|mua|can|cho toi xem|chot|chon|lay|giu(?: nguyen)?) )?"
    rf"(?P<item>{PRODUCT_NAMES}|vay|dam)(?: (?:mau )?(?P<color>{COLOR_NAMES}))?\b",
)
EXPLICIT_COLOR_CONFIRMATION = re.compile(
    r"^(?:(?:chot|giu(?: nguyen)?|chon|lay|doi sang|dung) )?"
    rf"(?:mau )?(?P<color>{COLOR_NAMES})\b",
)
CONFIRMATION_VERB = re.compile(r"^(?:chot|chon|lay|giu(?: nguyen)?) ")
CONFIRMATION_TAIL = {"", " nhe", " di", " nha", " cung duoc"}
RETRACTION = re.compile(r"\b(?:a thoi|thoi lay|thay vao do|bo het)\b")
AMBIGUOUS_CHOICE = re.compile(r"\b(?:hay|hoac|nhung|khong lay|khong mua|khong thich|doi sang|ngoai tru)\b")
PRODUCT_MENTION = re.compile(rf"\b(?:{PRODUCT_NAMES}|vay|dam)\b")
COLOR_MENTION = re.compile(rf"\b(?:{COLOR_NAMES})\b")
UNACCENTED_PHRASES = {
    "den": re.compile(r"^ (?:truoc|sau|kip|ngay|noi)\b"),
    "trang": re.compile(r"^ tri\b"),
    "be": re.compile(r"^ (?:trai|gai|nho)\b"),
}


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
    request = request.model_copy(update={"text": normalize_transcript(request.text)})
    confirmed, direct_choice = _confirmation(request.text, request.current)
    if direct_choice is not None:
        return response(direct_choice, request.current, profile, today())
    if config.ai_mode == "mock":
        value = _mock(request.text)
        if config.catalog_mode == "live" and isinstance(value, ShoppingIntent) and value.category is None:
            value = _store_intent(request.text)
        if request.current is not None and isinstance(value, ShoppingIntent) and value.category is None:
            raise AIUnavailable("Chưa hiểu phần bạn muốn đổi. Hãy sửa điều kiện trực tiếp hoặc nói lại ngắn hơn.")
        if isinstance(value, IntentDelta) and request.current is None:
            value = ShoppingIntent.model_validate(value.set)
        return response(value, request.current, profile, today())
    system = (Path(__file__).resolve().parents[1] / "prompts/intent.md").read_text(encoding="utf-8")
    current = request.current.model_dump(mode="json", exclude={"deliver_by"}) if request.current else None
    user = json.dumps({"text": request.text, "current": current}, ensure_ascii=False)
    deadline = monotonic() + 30
    retry = llm_client.RetryState()
    schema = ParsedOutput.model_json_schema()
    for _ in range(2):
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise AIRequestFailed("AI phản hồi chậm; vui lòng thử lại.")
        output = None
        try:
            output = ParsedOutput.model_validate(
                llm_client.chat_json(system, user, timeout=remaining, json_schema=schema,
                                     retry=retry)
            )
            value = (
                output.delta if output.mode == "delta" else ShoppingIntent.model_validate(output.intent.model_dump())
            )
            if isinstance(value, IntentDelta) and request.current is None:
                # Kiểm delta trên yêu cầu trống trước khi dùng như yêu cầu mới.
                value, _ = apply(ShoppingIntent(), value)
            if isinstance(value, ShoppingIntent):
                value = _ground_implicit_labels(request.text, value)
            elif request.current is not None:
                value = _preserve_unmentioned_labels(request.text, request.current, value, confirmed)
            return response(value, request.current, profile, today())
        except AIRequestFailed:
            raise
        except (ValidationError, ValueError, AIUnavailable):
            if output is not None and output.delta is not None:
                overlap = set(output.delta.set) & set(output.delta.unset)
                if overlap:
                    unset = schema["$defs"]["IntentDelta"]["properties"]["unset"]
                    allowed = [key for key in unset["items"]["enum"] if key not in output.delta.set]
                    if allowed:
                        unset["items"]["enum"] = allowed
                    else:
                        unset["maxItems"] = 0
            system += (
                "\nPhản hồi trước chưa hợp lệ. Hãy tạo lại JSON theo schema. "
                "Nếu đổi giá trị một điều kiện, chỉ đặt khóa đó trong set, tuyệt đối không thêm vào unset. "
                "Mỗi khóa trong unset chỉ được xuất hiện một lần. "
                "Khi tìm sản phẩm mới rõ ràng, trả mode=new với intent mới."
            )
            continue
    raise AIUnavailable("Chưa hiểu được yêu cầu; bạn nói lại ngắn hơn nhé.")


def _ground_implicit_labels(text: str, intent: ShoppingIntent) -> ShoppingIntent:
    """Bỏ nhãn gợi ý khi cụm sản phẩm trực tiếp xác nhận đúng giá trị model đã chọn."""
    if not {"category", "color"}.intersection(intent.inferred_fields):
        return intent
    explicit = _explicit_fields(text, intent)
    return intent.model_copy(update={"inferred_fields": [
        field for field in intent.inferred_fields if field not in explicit
    ]})


def _confirmation(text: str, current: ShoppingIntent | None) -> tuple[set[str], IntentDelta | None]:
    if current is None or text.rstrip().endswith("?"):
        return set(), None
    words = normalize(text)
    if not CONFIRMATION_VERB.match(words):
        return set(), None
    mention = EXPLICIT_PRODUCT.match(words) or EXPLICIT_COLOR_CONFIRMATION.match(words)
    if mention is None:
        return set(), None
    tail = words[mention.end():]
    if RETRACTION.search(tail):
        return set(), None
    selection = {}
    if item := mention.groupdict().get("item"):
        selection["category"] = classify(item)
    if alias := mention["color"]:
        selection["color"] = COLORS[alias]
    candidate = current.model_copy(update=selection)
    explicit = _explicit_fields(text, candidate, allow_color_only=True)
    if explicit and explicit == selection.keys() and tail in CONFIRMATION_TAIL:
        return set(), IntentDelta(set=selection)
    confirmed = {field for field in explicit if selection[field] == getattr(current, field)}
    return confirmed, None


def _preserve_unmentioned_labels(
    text: str, current: ShoppingIntent, delta: IntentDelta, confirmed: set[str],
) -> IntentDelta:
    if set(delta.set) & set(delta.unset):
        return delta  # Vẫn để core báo lỗi và thử lại output mâu thuẫn.
    repeated = {
        field for field in ("category", "color")
        if field in current.inferred_fields and field in delta.set
        and delta.set[field] == getattr(current, field)
    }
    if not repeated and not confirmed:
        return delta
    evidence = set() if text.rstrip().endswith("?") or RETRACTION.search(normalize(text)) else (
        confirmed or _explicit_fields(text, current, allow_color_only=True)
    )
    unconfirmed = repeated - evidence
    changes = {key: value for key, value in delta.set.items() if key not in unconfirmed}
    for field in confirmed:
        if field not in delta.set and field not in delta.unset:
            changes[field] = getattr(current, field)
    return IntentDelta(set=changes, unset=delta.unset)


def _explicit_fields(text: str, intent: ShoppingIntent, *, allow_color_only: bool = False) -> set[str]:
    words = normalize(text)
    mention = EXPLICIT_PRODUCT.match(words)
    if mention is None and allow_color_only:
        mention = EXPLICIT_COLOR_CONFIRMATION.match(words)
    if mention is None:
        return set()
    original = _normalize(unicodedata.normalize("NFC", text)).split()

    def spelling(offset: int, alias: str) -> str:
        start = words[:offset].count(" ")
        return " ".join(original[start:start + len(alias.split())])

    def genuine_color(offset: int, end: int, alias: str) -> bool:
        raw = spelling(offset, alias)
        if raw != alias:
            return raw == COLOR_SPELLINGS.get(alias)
        ambiguous_tail = UNACCENTED_PHRASES.get(alias)
        return not (ambiguous_tail and ambiguous_tail.match(words[end:]))

    item = mention.groupdict().get("item")
    tail = words[mention.end():]
    ambiguous = AMBIGUOUS_CHOICE.search(tail)
    if (ambiguous or "/" in text) and PRODUCT_MENTION.search(tail):
        return set()
    if item is not None and classify(item) != intent.category:
        return set()
    if item in {"vay", "dam"}:
        raw_item = spelling(mention.start("item"), item)
        canonical = "váy" if item == "vay" else "đầm"
        if raw_item != canonical and (raw_item != item or not (mention.start("item") or mention["color"])):
            return set()
    explicit = {"category"} if item is not None else set()
    alias = mention["color"]
    if alias and COLORS[alias] == intent.color and not ambiguous:
        other_color = any(genuine_color(m.start(), m.end(), m[0])
                          for m in COLOR_MENTION.finditer(words, mention.end()))
        if not other_color and genuine_color(mention.start("color"), mention.end("color"), alias):
            explicit.add("color")
    return explicit


def _store_intent(text: str) -> ShoppingIntent:
    """Hiểu câu tìm đơn giản cho catalog thật khi chạy demo không có LLM."""
    grouped = re.sub(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d.,])", lambda m: m[0].replace(".", ""), text)
    if re.search(r"\d[.,]\d", grouped):
        return ShoppingIntent()
    line = re.fullmatch(
        r"(?:(?:tim(?: giup toi)?|xem|mua|toi muon mua|cho toi xem) )?"
        rf"(?P<item>{PRODUCT_NAMES})"
        rf"(?: (?:mau )?(?P<color>{COLOR_NAMES}))?"
        r"(?: (?:duoi|toi da|khong qua|ngan sach)(?: la)? (?P<number>[0-9]{1,9})"
        r"\s*(?P<unit>nghin|ngan|k|dong|d|vnd))?(?: ca ship)?(?: nhe)?",
        normalize(grouped.replace("₫", "đ")),
    )
    if line is None:
        return ShoppingIntent()
    amount = None
    if number := line["number"]:
        amount = int(number) * (1000 if line["unit"] in {"nghin", "ngan", "k"} else 1)
    return ShoppingIntent(category=classify(line["item"]), color=COLORS.get(line["color"]), budget_max_vnd=amount)
