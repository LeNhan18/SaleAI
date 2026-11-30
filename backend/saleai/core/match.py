from saleai.schemas.shop import Category, CheckResult, Color, Offer


def check_color(offer: Offer, color: Color | None) -> CheckResult:
    passed = color is None or offer.color == color
    return CheckResult(name="color", status="pass" if passed else "fail",
                       reason="ok" if passed else "color_mismatch", message=f"Màu {offer.color_label}.")


def check_category(offer: Offer, category: Category | None) -> CheckResult:
    passed = category is None or offer.category == category
    return CheckResult(name="category", status="pass" if passed else "fail",
                       reason="ok" if passed else "category_mismatch", message="Kiểm tra danh mục.")
