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
                "v1\nViết một câu tóm tắt mua sắm ngắn bằng tiếng Việt chỉ từ JSON dữ kiện. "
                "Không bịa số, size hay thứ/ngày. Không cam kết vừa/giao chắc chắn. "
                "Giữ cảnh báo của các check chưa pass. Tiền ghi đủ VND; ngày ghi ISO. Trả {text}.",
                json.dumps(data, ensure_ascii=False),
                max_tokens=300,
                timeout=5,
                json_schema=SummaryOutput.model_json_schema(),
            )
        )
        return output.text if acceptable(output.text, result, numbers, sizes) else template
    except (AIUnavailable, ValidationError, ValueError):
        return template
