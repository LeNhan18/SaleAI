from saleai.schemas.shop import CheckResult, Fit, Measurements, SizeChart

EASE = {"om": 4, "regular": 8, "rong": 14}


def recommend(chart: SizeChart | None, measurements: Measurements | None, fit: Fit | None = None
              ) -> tuple[str | None, float | None, float | None, CheckResult]:
    if chart is None or not chart.rows:
        return None, None, None, CheckResult(name="size", status="unverified", reason="no_size_chart",
                                            message="Chưa có bảng size của shop.")
    if measurements is None or measurements.chest_cm is None:
        return None, None, None, CheckResult(name="size", status="unverified", reason="no_measurements",
                                            message="Chưa có số đo ngực.")
    need = measurements.chest_cm + (EASE[fit or "regular"] if chart.measure_type == "garment" else 0)
    if any(row.chest_cm is None for row in chart.rows):
        return None, need, None, CheckResult(name="size", status="unverified", reason="no_size_chart",
                                            message="Bảng size thiếu số đo ngực.")
    rows = [row for row in chart.rows if row.chest_cm >= need and not (
        row.shoulder_cm is not None and measurements.shoulder_cm is not None
        and row.shoulder_cm < measurements.shoulder_cm - 1
    )]
    if not rows:
        return None, need, None, CheckResult(name="size", status="fail", reason="size_not_found",
                                            message="Không có size đủ số đo.", numbers={"need_chest_cm": need})
    row = min(rows, key=lambda row: row.chest_cm)
    numbers = {"size": row.size, "need_chest_cm": need, "row_chest_cm": row.chest_cm}
    return row.size, need, row.chest_cm, CheckResult(
        name="size", status="pass", reason="ok", numbers=numbers,
        message=f"Size {row.size} theo bảng shop: ngực {row.chest_cm:g}cm, cần ≥ {need:g}cm.",
    )


def verify_selected(chart: SizeChart | None, measurements: Measurements | None, fit: Fit | None, selected: str
                    ) -> tuple[str | None, float | None, float | None, CheckResult]:
    if chart is None:
        return recommend(chart, measurements, fit)
    row = next((row for row in chart.rows if row.size == selected), None)
    if row is None:
        return None, None, None, CheckResult(name="size", status="unverified", reason="no_size_chart",
                                            message="Chưa có số đo size đã chọn.")
    return recommend(SizeChart(measure_type=chart.measure_type, rows=[row]), measurements, fit)
