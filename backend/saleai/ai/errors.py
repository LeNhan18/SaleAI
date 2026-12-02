"""Lỗi AI an toàn để hiển thị; không đính kèm dữ liệu người dùng hoặc lỗi từ SDK."""


class AIUnavailable(RuntimeError):
    pass


class AIRequestFailed(AIUnavailable):
    """Lỗi gửi yêu cầu hoặc cấu hình. Thử giải mã lại model không sửa được lỗi này."""


class AudioInputError(ValueError):
    pass


class ImageInputError(ValueError):
    pass


class ServiceBusy(RuntimeError):
    pass
