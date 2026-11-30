from saleai.schemas.shop import CheckResult, Offer


def check(offer: Offer, size: str | None) -> CheckResult:
    count = offer.stock_by_size.get(size) if size and offer.stock_by_size is not None else None
    if count is None or count < 0:
        return CheckResult(name="stock", status="unverified", reason="stock_unknown",
                           message="Chưa xác minh tồn kho đúng size và màu.", numbers={"size": size, "stock": None})
    return CheckResult(name="stock", status="pass" if count > 0 else "fail",
                       reason="ok" if count > 0 else "out_of_stock",
                       message=f"Còn {count} sản phẩm size {size}." if count else f"Hết size {size}.",
                       numbers={"size": size, "stock": count})
