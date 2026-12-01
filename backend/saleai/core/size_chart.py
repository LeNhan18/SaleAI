"""Parser bảo thủ cho một bảng size rõ cột và đơn vị cm; không suy đoán số đo."""

from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser
from typing import Literal

from saleai.schemas.shop import SizeChart, SizeRow


class SizeChartParseError(ValueError):
    pass


def _invalid() -> SizeChartParseError:
    return SizeChartParseError("Bảng size chưa rõ cột, đơn vị hoặc số đo; hãy nhập và xác nhận thủ công.")


class _Table(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self.row: list[str] = []
        self.cell: list[str] | None = None
        self.tables = 0
        self.in_table = False
        self.in_row = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.tables += 1
            if self.tables > 1:
                raise _invalid()
            self.in_table = True
        if tag == "tr":
            if not self.in_table or self.in_row:
                raise _invalid()
            self.in_row = True
            self.row = []
        if tag in {"td", "th"}:
            if not self.in_row or self.cell is not None:
                raise _invalid()
            if any(key in {"rowspan", "colspan"} and value != "1" for key, value in attrs):
                raise _invalid()
            self.cell = []

    def handle_data(self, data: str) -> None:
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"}:
            if self.cell is None:
                raise _invalid()
            self.row.append(" ".join(self.cell).strip())
            self.cell = None
        if tag == "tr":
            if not self.in_row or self.cell is not None or not self.row:
                raise _invalid()
            self.rows.append(self.row)
            self.in_row = False
        if tag == "table":
            if self.in_row or self.cell is not None or not self.in_table:
                raise _invalid()
            self.in_table = False


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _column(value: str) -> str:
    value = re.sub(r"\bcm\b", "", _normalize(value)).strip()
    aliases = {
        "size": "size",
        "co": "size",
        "co ao": "size",
        "nguc": "chest_cm",
        "vong nguc": "chest_cm",
        "nguc ao": "chest_cm",
        "chest": "chest_cm",
        "vai": "shoulder_cm",
        "rong vai": "shoulder_cm",
        "shoulder": "shoulder_cm",
        "dai": "length_cm",
        "dai ao": "length_cm",
        "chieu dai": "length_cm",
        "length": "length_cm",
        "eo": "waist_cm",
        "vong eo": "waist_cm",
        "waist": "waist_cm",
    }
    if value not in aliases:
        raise _invalid()  # Không nhân đôi "ngang ngực", không chuyển inch hoặc đoán cột.
    return aliases[value]


def _rows(text: str) -> list[list[str]]:
    if "<table" in text.casefold():
        parser = _Table()
        parser.feed(text)
        parser.close()
        if parser.in_table or parser.in_row or parser.cell is not None:
            raise _invalid()
        return parser.rows
    rows = []
    for line in text.splitlines():
        line = line.strip().strip("|").strip()
        if not line or re.fullmatch(r"[\s|:\-]+", line):
            continue
        cells = re.split(r"\s*\|\s*|\t|;|\s{2,}", line)
        if len(cells) == 1:
            # PaddleOCR có thể trả một dấu cách giữa mọi cột và giữa tên cột và (cm).
            line = re.sub(r"(?<=\w)\s+\(cm\)", "(cm)", line, flags=re.IGNORECASE)
            cells = line.split()
        rows.append(cells)
    return rows


def parse(text: str, measure_type: Literal["garment", "body"]) -> SizeChart:
    if not text.strip() or len(text) > 20000 or not re.search(r"\bcm\b", text, flags=re.IGNORECASE):
        raise _invalid()
    if measure_type not in {"garment", "body"}:
        raise _invalid()
    rows = _rows(text)
    header_index = next(
        (i for i, row in enumerate(rows) if any(_normalize(c) in {"size", "co", "co ao"} for c in row)), None
    )
    if header_index is None:
        raise _invalid()
    columns = [_column(value) for value in rows[header_index]]
    if len(set(columns)) != len(columns) or not {"size", "chest_cm"} <= set(columns):
        raise _invalid()
    data_rows = rows[header_index + 1 :]
    if not 1 <= len(data_rows) <= 20:
        raise _invalid()
    sizes = set()
    parsed = []
    for row in data_rows:
        if len(row) != len(columns):
            raise _invalid()
        cells = dict(zip(columns, row, strict=True))
        size = cells.pop("size").strip().upper()
        if size in sizes or not re.fullmatch(r"(?:XXXS|XXS|XS|S|M|L|XL|XXL|XXXL|[2-6]XL|\d{1,3})", size):
            raise _invalid()
        sizes.add(size)
        values = {}
        for column, raw in cells.items():
            raw = raw.strip()
            if raw in {"", "-", "?"} and column != "chest_cm":
                values[column] = None
                continue
            if not re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", raw):
                raise _invalid()
            value = float(raw.replace(",", "."))
            if not 0 < value < (100 if column == "shoulder_cm" else 250):
                raise _invalid()
            values[column] = value
        parsed.append(SizeRow(size=size, **values))
    return SizeChart(measure_type=measure_type, rows=parsed)
