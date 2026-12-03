"""Quy tắc tiền tự khai báo và giới hạn dữ liệu tài khoản."""

MAX_MONEY_VND = 1_000_000_000_000_000
HISTORY_LIMIT = 200
HISTORY_INTENT_BYTES = 8192
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60


def money_vnd(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_MONEY_VND:
        raise ValueError("Số tiền phải là số nguyên VND trong giới hạn cho phép.")
    return value


def page_size(value: int) -> int:
    if type(value) is not int or not 1 <= value <= 50:
        raise ValueError("Số bản ghi mỗi trang phải từ 1 đến 50.")
    return value
