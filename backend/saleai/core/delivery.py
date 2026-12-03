from datetime import date

from saleai.schemas.shop import CheckResult, Offer


def check(offer: Offer, deliver_by: date | None) -> CheckResult:
    numbers = {"eta_from": offer.eta_from.isoformat() if offer.eta_from else None,
               "eta_to": offer.eta_to.isoformat() if offer.eta_to else None,
               "deliver_by": deliver_by.isoformat() if deliver_by else None}
    status, reason, message = "pass", "ok", "Dự kiến giao kịp hạn."
    if deliver_by is None:
        reason, message = "no_deadline", "Không yêu cầu hạn giao."
    elif offer.eta_from is None or offer.eta_to is None or offer.eta_from > offer.eta_to:
        status, reason, message = "unverified", "eta_unknown", "Chưa xác minh ngày giao."
    elif offer.eta_to <= deliver_by:
        pass
    elif offer.eta_from > deliver_by:
        status, reason, message = "fail", "late", "Dự kiến giao sau hạn."
    else:
        status, reason, message = "unverified", "may_be_late", "Có thể giao trễ."
    return CheckResult(name="delivery", status=status, reason=reason, message=message, numbers=numbers)
