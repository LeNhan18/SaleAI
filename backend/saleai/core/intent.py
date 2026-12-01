from datetime import date

from saleai.core.deadline import resolve
from saleai.core.delta import apply
from saleai.schemas.shop import IntentDelta, IntentResponse, Profile, ShoppingIntent


def finalize(intent: ShoppingIntent, profile: Profile | None, today: date) -> ShoppingIntent:
    data = {"deliver_by": resolve(intent.deadline, today)}
    if intent.budget_max_vnd is None and profile is not None and intent.profile_mode == "self":
        data["budget_max_vnd"] = profile.default_budget_vnd
    return intent.model_copy(update=data)


def response(value: ShoppingIntent | IntentDelta, current: ShoppingIntent | None,
             profile: Profile | None, today: date) -> IntentResponse:
    if isinstance(value, IntentDelta):
        if current is None:
            raise ValueError("Chưa có yêu cầu trước đó để sửa.")
        intent, changed = apply(current, value)
        mode = "delta"
    else:
        intent = value
        defaults = ShoppingIntent()
        changed = [key for key in intent.model_fields_set
                   if key not in {"inferred_fields", "deliver_by"} and getattr(intent, key) != getattr(defaults, key)]
        # Thứ tự schema ổn định giống fixture, không dùng thứ tự set.
        changed = [key for key in ShoppingIntent.model_fields if key in changed]
        mode = "new"
    final = finalize(intent, profile, today)
    if final.budget_max_vnd != intent.budget_max_vnd and "budget_max_vnd" not in changed:
        changed.append("budget_max_vnd")
    return IntentResponse(intent=final, mode=mode, changed_fields=changed,
                          needs_clarification=["category"] if final.category is None else [])
