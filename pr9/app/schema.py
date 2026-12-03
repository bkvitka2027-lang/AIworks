from pydantic import BaseModel, Field, ValidationError
from typing import Optional
import json
import re


class ParsedRequest(BaseModel):
    request_type: str = Field(
        description="Тип звернення: return, cancel, status, other, unclear"
    )
    order_id: Optional[str] = Field(
        None, description="Номер замовлення, якщо клієнт його назвав (тільки цифри)"
    )
    product_name: Optional[str] = Field(
        None, description="Назва товару, якщо клієнт її назвав"
    )
    reason: Optional[str] = Field(
        None, description="Причина повернення (наприклад, 'не підійшов', 'брак', 'пошкоджений')"
    )
    comment: Optional[str] = Field(
        None, description="Додатковий коментар клієнта"
    )


def request_schema() -> dict:
    return ParsedRequest.model_json_schema()


def validate(raw: str) -> dict:
    cleaned = raw.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    
    match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if match:
        cleaned = match.group(0)

    try:
        data = json.loads(cleaned)
        parsed = ParsedRequest(**data)
        return parsed.model_dump()
    except json.JSONDecodeError as e:
        raise ValueError(f"Невалідний JSON: {e}")
    except ValidationError as e:
        raise ValueError(f"Помилка схеми: {e}")