import pytest

from saleai.core.size import recommend
from saleai.core.size_chart import SizeChartParseError, parse
from saleai.schemas.shop import Measurements

TABLE = "Size | Ngực (cm) | Vai (cm) | Dài (cm)\nM | 96 | 42 | 70\nL | 102 | 44 | 72"


def test_parse_plain_markdown_and_body_semantics():
    chart = parse(TABLE, "garment")
    assert chart.rows[1].model_dump() == {
        "size": "L",
        "chest_cm": 102,
        "shoulder_cm": 44,
        "length_cm": 72,
        "waist_cm": None,
    }
    assert recommend(chart, Measurements(chest_cm=92, shoulder_cm=44))[0] == "L"
    body = parse(TABLE, "body")
    assert recommend(body, Measurements(chest_cm=92))[0] == "M"
    markdown = "| Size | Nguc (cm) | Vai (cm) |\n| --- | --- | --- |\n| L | 100,5 | - |"
    row = parse(markdown, "garment").rows[0]
    assert row.chest_cm == 100.5 and row.shoulder_cm is None


def test_parse_html_and_optional_columns():
    html = "<table><tr><th>Size</th><th>Vòng ngực (cm)</th></tr><tr><td>L</td><td>104</td></tr></table>"
    assert parse(html, "garment").rows[0].chest_cm == 104
    assert parse("Size\tChest (cm)\tWaist (cm)\nL\t104\t88", "body").rows[0].waist_cm == 88


@pytest.mark.parametrize("text", [
    "Size Vòng ngực (cm) Rộng vai (cm)\nL 104 44",
    "Đơn vị: cm\nSize Vòng ngực Rộng vai\nL 104 44",
    "Bảng size\nĐơn vị: cm\nSize | Vòng ngực | Rộng vai\nL | 104 | 44",
    "Bảng size áo sơ mi\nSize | Vòng ngực (cm) | Rộng vai (cm)\nL | 104 | 44",
    "Đơn vị | cm\nSize | Vòng ngực | Rộng vai\nL | 104 | 44",
    "Bảng size (cm)\nSize | Vòng ngực | Rộng vai\nL | 104 | 44",
    "Size | Vòng ngực | Rộng vai\nL | 104 | 44\nĐơn vị đo: cm",
    "<table><caption>Đơn vị: cm</caption><tr><th>Size</th><th>Vòng ngực</th><th>Rộng vai</th></tr>"
    "<tr><td>L</td><td>104</td><td>44</td></tr></table>",
])
def test_parse_explicit_global_units_and_vietnamese_multitoken_headers(text):
    row = parse(text, "garment").rows[0]
    assert (row.size, row.chest_cm, row.shoulder_cm) == ("L", 104, 44)


@pytest.mark.parametrize("text", [
    "Đơn vị: cm\nSize Vòng eo Chiều dài\nM 74 98\nL 82 101",
    "Size | Vòng ngực (cm) | Vòng eo (cm) | Dài (cm)\nM | - | 74 | 98\nL | - | 82 | 101",
    "Size\tVòng eo (cm)\tDài (cm)\tVòng ngực (cm)\nM\t74\t98\t\nL\t82\t101\t",
    "| Size | Vòng eo (cm) | Dài (cm) | Vòng ngực (cm) |\n| M | 74 | 98 ||\n| L | 82 | 101 ||",
])
def test_parse_waist_sizing_table_without_fabricating_chest(text):
    rows = parse(text, "garment").rows
    assert [(row.size, row.waist_cm, row.length_cm, row.chest_cm) for row in rows] == [
        ("M", 74, 98, None), ("L", 82, 101, None),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Size | Ngực\nL | 104",
        "Size | Dài (cm)\nL | 104",
        "Size | Vòng eo (cm)\nM | 74\nL | -",
        "Size | Ngực (cm) | Vòng eo (cm)\nM | 98 | -\nL | - | 82",
        "Ảnh có khung Ảnh 30 cm\nSize | Ngực\nL | 38",
        "Size | Ngực (cm) | Vai\nL | 104 | 17",
        "Size (cm) | Ngực\nL | 38",
        "Size | Ngực (cm²)\nL | 104",
        "Size Ngực (cm%)\nL 104",
        "Đơn vị: cm%\nSize | Ngực\nL | 104",
        "Đơn vị: cm\nSize | Vòng ngực (″) | Rộng vai\nL | 38 | 44",
        'Đơn vị: cm\nSize | Vòng ngực (") | Rộng vai\nL | 38 | 44',
        "Đơn vị: inch\nSize | Ngực (cm)\nL | 38",
        "Đơn vị | inch\nSize | Ngực (cm)\nL | 38",
        "Đơn vị: cm\nSize | Ngực (inch)\nL | 38",
        "Size | Ngực (cm)\nL | 38\nĐơn vị: inch",
        "<p>Đơn vị: cm</p><table><tr><th>Size</th><th>Ngực</th></tr><tr><td>L</td><td>38</td></tr></table>",
        "<table><tr><th>Size</th><th>Ngực (cm)</th></tr><tr><td>L</td><td><script>38</script></td></tr></table>",
        "<table><caption>Số đo tính theo inch</caption><tr><th>Size</th><th>Ngực (cm)</th></tr>"
        "<tr><td>L</td><td>38</td></tr></table>",
        "Size | Ngang ngực (cm)\nL | 52",
        "Size | Ngực (inch)\nL | 40",
        "Size | Ngực (cm)\nL | 98-104",
        "Size | Ngực (cm)\nL | 1O4",
        "Size | Ngực (cm)\nL | -",
        "Size | Ngực (cm)\nL | 0",
        "Size | Ngực (cm)\nL | NaN",
        "Size | Ngực (cm)\nL | 104\nL | 110",
        "Size | Ngực (cm) | Ngực (cm)\nL | 104 | 106",
        "Size | Ngực (cm)\nL | 104 | 44",
        "Size | Ngực (cm)\nL | 104\nSize | Ngực (cm)\nL | 110",
        "<table><tr><th>Size</th><th>Ngực (cm)</th></tr><tr><td>L</td><td>104</td></tr>",
        "<table><tr><th>Size</th><th colspan='2'>Ngực (cm)</th></tr><tr><td>L</td><td>104</td></tr></table>",
    ],
)
def test_ambiguous_or_missing_data_is_rejected(text):
    with pytest.raises(SizeChartParseError):
        parse(text, "garment")
