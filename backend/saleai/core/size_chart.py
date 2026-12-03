"""Parser bảo thủ cho một bảng size rõ cột và đơn vị cm; không suy đoán số đo."""

from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser
from typing import Literal

from saleai.schemas.shop import SizeChart, SizeRow

_COLUMNS = {
    "size": "size", "co": "size", "co ao": "size",
    "nguc": "chest_cm", "vong nguc": "chest_cm", "nguc ao": "chest_cm", "chest": "chest_cm",
    "vai": "shoulder_cm", "rong vai": "shoulder_cm", "shoulder": "shoulder_cm",
    "dai": "length_cm", "dai ao": "length_cm", "chieu dai": "length_cm", "length": "length_cm",
    "eo": "waist_cm", "vong eo": "waist_cm", "waist": "waist_cm",
}
_HEADER_CELL = re.compile(
    rf"(?:{'|'.join(sorted(_COLUMNS, key=len, reverse=True))})(?: cm)?(?= |$) ?",
)
_UNIT_LABEL = re.compile(r"(?:don vi(?: do)?|units?|so do (?:duoc )?tinh (?:theo|bang)|measurements in)(?: (.*))?")
_TABLE_TITLE = re.compile(r"(?:bang size|size chart)(?: (.*))?")
_TITLE_UNITS = {"cm", "mm", "m", "in", "inch", "inches", "ft", "feet", "kg"}
_UNIT_SYMBOL = re.compile(r"""[%'"″′“”‘’]""")
_PRIMARY_MEASUREMENTS = {"chest_cm", "waist_cm"}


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
        self.caption: list[str] | None = None
        self.in_caption = False
        self.tables = 0
        self.in_table = False
        self.in_row = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            raise _invalid()
        if tag == "table":
            self.tables += 1
            if self.tables > 1:
                raise _invalid()
            self.in_table = True
        if tag == "caption":
            if not self.in_table or self.in_row or self.caption is not None or self.rows:
                raise _invalid()
            self.caption = []
            self.in_caption = True
        if tag == "tr":
            if not self.in_table or self.in_row or self.in_caption:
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
        elif self.in_caption and self.caption is not None:
            self.caption.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "caption":
            if not self.in_caption:
                raise _invalid()
            self.in_caption = False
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
            if self.in_row or self.cell is not None or self.in_caption or not self.in_table:
                raise _invalid()
            self.in_table = False


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).casefold().replace("đ", "d")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _has_unit_symbol(value: str) -> bool:
    return _UNIT_SYMBOL.search(unicodedata.normalize("NFKC", value)) is not None


def _column(value: str) -> tuple[str, bool]:
    if _has_unit_symbol(value):
        raise _invalid()
    label = _normalize(value)
    name = _COLUMNS.get(label.removesuffix(" cm"))
    declared = label.endswith(" cm")
    if name is None or (name == "size" and declared):
        raise _invalid()  # Không nhân đôi "ngang ngực", không chuyển inch hoặc đoán cột.
    return name, declared


def _undelimited_header(line: str, normalized: str) -> list[str]:
    """Tách tên cột nhiều từ khi PaddleOCR trả một dấu cách giữa mọi từ."""
    if _has_unit_symbol(line):
        return []
    cells = []
    offset = 0
    while offset < len(normalized):
        match = _HEADER_CELL.match(normalized, offset)
        if match is None:
            return []
        cells.append(match[0].strip())
        offset = match.end()
    return cells if any(_COLUMNS.get(cell) == "size" for cell in cells) else []


def _unit_label(row: list[str], *, allow_title: bool = False) -> bool:
    raw = " ".join(row)
    text = _normalize(raw)
    label = _UNIT_LABEL.fullmatch(text)
    if label is None and allow_title:
        title = _TABLE_TITLE.fullmatch(text)
        if title and title[1] in _TITLE_UNITS:
            label = title
    if label is None:
        return False
    if label[1] != "cm" or _has_unit_symbol(raw):
        raise _invalid()
    return True


def _rows(text: str) -> list[list[str]]:
    if "<table" in text.casefold():
        parser = _Table()
        parser.feed(text)
        parser.close()
        if parser.in_table or parser.in_row or parser.cell is not None:
            raise _invalid()
        return ([[" ".join(parser.caption)]] if parser.caption else []) + parser.rows
    rows = []
    for line in text.splitlines():
        if not line.strip() or re.fullmatch(r"[\s|:\-]+", line):
            continue
        if "|" in line:
            line = line.strip().removeprefix("|").removesuffix("|")
        cells = [cell.strip() for cell in re.split(r"\s*\|\s*|\t|;", line)]
        if len(cells) == 1:
            normalized = _normalize(line)
            if not _UNIT_LABEL.fullmatch(normalized) and not _TABLE_TITLE.fullmatch(normalized):
                cells = _undelimited_header(line, normalized) or line.split()
        rows.append(cells)
    return rows


def parse(text: str, measure_type: Literal["garment", "body"]) -> SizeChart:
    if not text.strip() or len(text) > 20000:
        raise _invalid()
    if measure_type not in {"garment", "body"}:
        raise _invalid()
    rows = _rows(text)
    header_index = next(
        (i for i, row in enumerate(rows) if any(_normalize(c) in {"size", "co", "co ao"} for c in row)), None
    )
    if header_index is None:
        raise _invalid()
    headers = [_column(value) for value in rows[header_index]]
    columns = [name for name, _ in headers]
    primary = _PRIMARY_MEASUREMENTS.intersection(columns)
    if len(set(columns)) != len(columns) or "size" not in columns or not primary:
        raise _invalid()
    data_rows = rows[header_index + 1 :]
    unit_declarations = [_unit_label(row, allow_title=True) for row in rows[:header_index]]
    if data_rows and _unit_label(data_rows[-1]):
        unit_declarations.append(True)
        data_rows.pop()
    if not any(unit_declarations) and any(name != "size" and not cm for name, cm in headers):
        raise _invalid()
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
            if raw in {"", "-", "?"}:
                values[column] = None
                continue
            if not re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", raw):
                raise _invalid()
            value = float(raw.replace(",", "."))
            if not 0 < value < (100 if column == "shoulder_cm" else 250):
                raise _invalid()
            values[column] = value
        parsed.append(SizeRow(size=size, **values))
    if not any(all(getattr(row, field) is not None for row in parsed) for field in primary):
        raise _invalid()
    return SizeChart(measure_type=measure_type, rows=parsed)
