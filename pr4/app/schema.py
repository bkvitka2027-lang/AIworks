from pydantic import BaseModel, Field
from typing import Optional, Literal

class AssistantResponse(BaseModel):
    answer_text: str = Field(description="Текст відповіді для клієнта")
    topic: Literal["return", "delivery", "payment", "other", "unknown"] = Field(description="Тема звернення")
    based_on_rules: bool = Field(description="Чи відповідь ґрунтується на правилах")
    needs_clarification: bool = Field(description="Чи потрібне уточнення")
    escalate_to_operator: bool = Field(description="Чи передати оператору")
    order_number: Optional[str] = Field(None, description="Номер замовлення, якщо названий")