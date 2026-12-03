from saleai.schemas.shop import CheckResult, Offer


def check(offer: Offer, size: str | None) -> CheckResult:
    count = offer.stock_by_size.get(size) if size and offer.stock_by_size is not None else None
    if count is None or count < 0:
        if offer.source == "woocommerce" and offer.in_stock is not None and size in (None, offer.variant_size):
            # Với sản phẩm nhiều lựa chọn, trạng thái chung không chứng minh còn một size cụ thể.
            available = offer.in_stock
            label = f" size {offer.variant_size}" if offer.variant_size else ""
            return CheckResult(name="stock", status="pass" if available else "fail",
                               reason="ok" if available else "out_of_stock",
                               message=("Còn hàng" if available else "Hết hàng") + label + ".",
                               numbers={"size": offer.variant_size, "stock": None})
        return CheckResult(name="stock", status="unverified", reason="stock_unknown",
                           message="Chưa xác minh tồn kho đúng size và màu.", numbers={"size": size, "stock": None})
    return CheckResult(name="stock", status="pass" if count > 0 else "fail",
                       reason="ok" if count > 0 else "out_of_stock",
                       message=f"Còn {count} sản phẩm size {size}." if count else f"Hết size {size}.",
                       numbers={"size": size, "stock": count})
