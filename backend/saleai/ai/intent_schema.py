"""Schema dành riêng cho LLM: không có deliver_by do core sở hữu."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, create_model, model_validator

from saleai.schemas.shop import IntentDelta, ShoppingIntent

AIIntent = create_model(
    "AIIntent",
    __config__=ConfigDict(extra="forbid"),
    **{name: (field.annotation, field) for name, field in ShoppingIntent.model_fields.items() if name != "deliver_by"},
)


class ParsedOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["new", "delta"]
    intent: AIIntent | None = None
    delta: IntentDelta | None = None

    @model_validator(mode="after")
    def exclusive_payload(self) -> "ParsedOutput":
        if self.mode == "new" and (self.intent is None or self.delta is not None):
            raise ValueError("Cần một intent mới.")
        if self.mode == "delta" and (self.delta is None or self.intent is not None):
            raise ValueError("Cần một delta.")
        return self
