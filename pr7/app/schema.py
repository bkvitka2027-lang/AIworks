from pydantic import BaseModel, Field
from typing import List, Optional


class Item(BaseModel):
    name: Optional[str] = Field(None, description="Найменування товару/послуги")
    unit: Optional[str] = Field(None, description="Одиниця виміру")
    quantity: Optional[float] = Field(None, description="Кількість")
    price: Optional[float] = Field(None, description="Ціна")
    amount: Optional[float] = Field(None, description="Сума рядка")


class ExtractedDocument(BaseModel):
    document_type: Optional[str] = Field(None, description="Тип документа: 'рахунок' або 'інший'")
    invoice_number: Optional[str] = Field(None, description="Номер рахунку")
    invoice_date: Optional[str] = Field(None, description="Дата рахунку")
    due_date: Optional[str] = Field(None, description="Строк дії (якщо є)")
    supplier_name: Optional[str] = Field(None, description="Назва постачальника")
    supplier_code: Optional[str] = Field(None, description="Код ЄДРПОУ або РНОКПП постачальника")
    supplier_iban: Optional[str] = Field(None, description="IBAN постачальника")
    buyer_name: Optional[str] = Field(None, description="Назва покупця")
    buyer_code: Optional[str] = Field(None, description="Код ЄДРПОУ покупця")
    items: List[Item] = Field(default_factory=list, description="Таблиця позицій")
    total_without_vat: Optional[float] = Field(None, description="Разом без ПДВ")
    vat_amount: Optional[float] = Field(None, description="Сума ПДВ")
    total_with_vat: Optional[float] = Field(None, description="Усього до сплати")


def output_schema() -> dict:
    return ExtractedDocument.model_json_schema()


def validate(raw: str) -> dict:
    import json
    from pydantic import ValidationError
    try:
        data = json.loads(raw)
        parsed = ExtractedDocument(**data)
        return parsed.model_dump()
    except json.JSONDecodeError as e:
        raise ValueError(f"Невалідний JSON: {e}")
    except ValidationError as e:
        raise ValueError(f"Помилка схеми: {e}")