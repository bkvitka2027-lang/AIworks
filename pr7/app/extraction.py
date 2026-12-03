import time
from dataclasses import dataclass, field

from .rules import Issue, check as check_rules
from .images import prepare, ImageError
from .schema import validate
from .llm import extract, LLMError


@dataclass
class Result:
    decision: str
    reasons: list[str] = field(default_factory=list)
    document: dict | None = None
    issues: list[Issue] = field(default_factory=list)
    image: dict = field(default_factory=dict)
    model: str | None = None
    elapsed: dict = field(default_factory=dict)
    usage: dict | None = None


def decide(document: dict, issues: list[Issue]) -> tuple[str, list[str]]:
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]

    if not document or document.get("document_type", "").lower() not in ("рахунок", "рахунок на оплату"):
        return "reject", ["Це не рахунок на оплату"]

    if errors:
        return "review", [i.message for i in errors]

    if warnings:
        return "review", [i.message for i in warnings]

    return "auto", ["Усі перевірки пройдено"]


def process(content: bytes) -> Result:
    elapsed = {}
    
    # 1. Підготовка зображення
    t0 = time.time()
    try:
        image = prepare(content)
    except ImageError as e:
        return Result(
            decision="reject",
            reasons=[str(e)],
            image={},
            elapsed={"prepare": time.time() - t0},
        )
    elapsed["prepare"] = time.time() - t0

    # 2. Вилучення даних моделлю
    t1 = time.time()
    try:
        llm_result = extract(image)
    except LLMError as e:
        return Result(
            decision="reject",
            reasons=[str(e)],
            image={"original": image.original, "sent": image.sent},
            elapsed=elapsed,
        )
    except Exception as e:
        return Result(
            decision="reject",
            reasons=[f"Помилка вилучення: {e}"],
            image={"original": image.original, "sent": image.sent},
            elapsed=elapsed,
        )
    elapsed["extraction"] = time.time() - t1

    raw_json = llm_result["raw"]
    model_name = llm_result["model"]
    usage = llm_result["usage"]

    # 3. Перевірка схеми
    t2 = time.time()
    try:
        document = validate(raw_json)
    except ValueError as e:
        return Result(
            decision="review",
            reasons=[f"Модель повернула невалідний JSON: {e}"],
            image={"original": image.original, "sent": image.sent},
            model=model_name,
            elapsed=elapsed,
            usage=usage,
        )
    
    # 4. Програмні правила
    issues = check_rules(document)
    elapsed["checks"] = time.time() - t2

    # 5. Рішення
    decision, reasons = decide(document, issues)

    return Result(
        decision=decision,
        reasons=reasons,
        document=document,
        issues=issues,
        image={"original": image.original, "sent": image.sent},
        model=model_name,
        elapsed=elapsed,
        usage=usage,
    )