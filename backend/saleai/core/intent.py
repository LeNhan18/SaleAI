from datetime import date

from saleai.core.deadline import resolve
from saleai.schemas.shop import Profile, ShoppingIntent


def finalize(intent: ShoppingIntent, profile: Profile | None, today: date) -> ShoppingIntent:
    data = {"deliver_by": resolve(intent.deadline, today)}
    if intent.budget_max_vnd is None and profile is not None and intent.profile_mode == "self":
        data["budget_max_vnd"] = profile.default_budget_vnd
    return intent.model_copy(update=data)
