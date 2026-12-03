from saleai.schemas.shop import IntentDelta, ShoppingIntent


def apply(intent: ShoppingIntent, delta: IntentDelta) -> tuple[ShoppingIntent, list[str]]:
    if len(delta.unset) != len(set(delta.unset)):
        raise ValueError("Mỗi trường chỉ được bỏ một lần.")
    if set(delta.set) & set(delta.unset):
        raise ValueError("Không thể vừa đặt vừa bỏ cùng một trường.")
    data = intent.model_dump()
    defaults = ShoppingIntent().model_dump()
    for key in delta.unset:
        data[key] = defaults[key]
    data.update(delta.set)
    data["inferred_fields"] = [key for key in intent.inferred_fields if key not in delta.set and key not in delta.unset]
    updated = ShoppingIntent.model_validate(data)
    changed = [key for key in [*delta.set, *delta.unset] if getattr(intent, key) != getattr(updated, key)]
    return updated, changed
