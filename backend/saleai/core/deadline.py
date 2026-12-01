from datetime import date, timedelta

from saleai.schemas.shop import DeadlineSpec


def resolve(spec: DeadlineSpec | None, today: date) -> date | None:
    if spec is None:
        return None
    if spec.kind == "date":
        return spec.date
    if spec.kind == "days":
        return today + timedelta(days=spec.days) if spec.days is not None else None
    if spec.weekday is None:
        return None
    offset = (spec.weekday - today.weekday()) % 7 or 7
    return today + timedelta(days=offset - (not spec.inclusive))
