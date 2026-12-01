"""Lỗi AI an toàn để hiển thị; không đính kèm dữ liệu người dùng hoặc lỗi từ SDK."""


class AIUnavailable(RuntimeError):
    pass


class AudioInputError(ValueError):
    pass


class ImageInputError(ValueError):
    pass


class ServiceBusy(RuntimeError):
    pass
