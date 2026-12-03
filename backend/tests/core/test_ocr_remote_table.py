import pytest

from saleai.core.size_chart import SizeChartParseError, parse


def test_single_space_table_from_ocr():
    chart = parse("Size Chest (cm) Shoulder (cm)\nM 96 42\nL 102 44", "garment")
    assert [(r.size, r.chest_cm, r.shoulder_cm) for r in chart.rows] == [("M", 96, 42), ("L", 102, 44)]
    with pytest.raises(SizeChartParseError):
        parse("Size Chest (cm) Shoulder (in)\nM 96 17", "garment")
