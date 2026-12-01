import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from saleai.ai import llm_client
from saleai.ai.errors import AIUnavailable
from saleai.config import Settings
from saleai.core.summary import acceptable, facts
from saleai.schemas.shop import RankedOffer


class SummaryOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=500)


def generate(result: RankedOffer, config: Settings) -> str:
    template = result.summary
    if config.ai_mode == "mock" or not result.all_pass:
        # Mẫu bị loại hoặc còn chưa xác minh dùng template ngay, không tốn lượt gọi LLM.
        return template
    data, numbers, sizes = facts(result)
    try:
        output = SummaryOutput.model_validate(
            llm_client.chat_json(
                "v2\nGhép các mệnh đề từ JSON dữ kiện, cách nhau bằng dấu phẩy. "
                "Mệnh đề hợp lệ gồm Tổng <total_vnd> VND cả ship, size <recommended_size>, "
                "dự kiến giao từ <eta_from> đến <eta_to>. Ngày dùng dạng ISO. "
                "Nếu chỉ một ngày thì viết dự kiến giao <ngày>. "
                "Bỏ mệnh đề thiếu dữ kiện. Không thêm lời quảng cáo hay cam kết. Trả {text}.",
                json.dumps(data, ensure_ascii=False),
                max_tokens=300,
                timeout=5,
                json_schema=SummaryOutput.model_json_schema(),
            )
        )
        return output.text if acceptable(output.text, result, numbers, sizes) else template
    except (AIUnavailable, ValidationError, ValueError):
        return template
