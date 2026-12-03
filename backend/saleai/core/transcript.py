"""Sửa lỗi ASR chắc chắn theo miền; không viết lại ý, tiền, size hoặc ngày."""

import re
import unicodedata

_ALIASES = (
    (re.compile(r"\báo\s+xơ\s*mi\b", re.IGNORECASE), "áo sơ mi"),
    (re.compile(r"\báo\s+sơ\s*my\b", re.IGNORECASE), "áo sơ mi"),
    (re.compile(r"\báo\s+sơmi\b", re.IGNORECASE), "áo sơ mi"),
    (re.compile(r"\báo\s+thung\b", re.IGNORECASE), "áo thun"),
    (re.compile(r"\bcả\s+(?:sip|xíp)\b", re.IGNORECASE), "cả ship"),
)


def normalize_transcript(text: str) -> str:
    """Chuẩn hóa hiển thị, giữ nguyên thứ tự từ và mọi dữ kiện ngoài alias."""
    clean = " ".join(unicodedata.normalize("NFC", text).split())
    for pattern, replacement in _ALIASES:
        def corrected(match: re.Match, replacement: str = replacement) -> str:
            original = match[0]
            if original.isupper():
                return replacement.upper()
            return replacement[0].upper() + replacement[1:] if original[0].isupper() else replacement

        clean = pattern.sub(corrected, clean)
    return clean
