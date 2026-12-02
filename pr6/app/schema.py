from pydantic import BaseModel, Field
from typing import List


class LLMAnswer(BaseModel):
    answer_text: str = Field(description="Текст відповіді для клієнта")
    source_ids: List[int] = Field(
        default_factory=list,
        description="Номери фрагментів (у квадратних дужках), на які спирається відповідь",
    )
    found: bool = Field(
        description="Чи є відповідь у наданих фрагментах (true) чи інформації немає (false)"
    )