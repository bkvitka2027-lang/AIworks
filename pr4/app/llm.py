from dotenv import load_dotenv
load_dotenv()

import os
import time
from typing import List, Dict, Optional
from openai import OpenAI, APIError, APITimeoutError, RateLimitError, AuthenticationError
from schema import AssistantResponse

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
)

MODEL = os.getenv("MODEL_NAME", "gpt-4o-mini")
MAX_HISTORY_TOKENS = int(os.getenv("MAX_HISTORY_TOKENS", "2000"))

RULES = open("context.md", encoding="utf-8").read()

SYSTEM_INSTRUCTION = f"""Ти — помічник служби підтримки інтернет-магазину.
Твоя задача — відповідати на звернення клієнтів, використовуючи ЛИШЕ надані правила.
Якщо правила не містять відповіді, скажи про це і запропонуй передати оператору.
Якщо звернення неоднозначне, попроси уточнення.
Відповідай у форматі JSON згідно зі схемою.

ПРАВИЛА:
{RULES}

Приклади:
1. Клієнт: "Як довго йде доставка?" -> {{"answer_text": "Стандартна доставка займає 3-5 робочих днів.", "topic": "delivery", "based_on_rules": true, "needs_clarification": false, "escalate_to_operator": false, "order_number": null}}
2. Клієнт: "Чи можу я повернути товар через місяць?" -> {{"answer_text": "На жаль, повернення можливе лише протягом 14 днів.", "topic": "return", "based_on_rules": true, "needs_clarification": false, "escalate_to_operator": false, "order_number": null}}
3. Клієнт: "Хочу повернути" -> {{"answer_text": "Будь ласка, надайте номер замовлення та причину повернення.", "topic": "return", "based_on_rules": true, "needs_clarification": true, "escalate_to_operator": false, "order_number": null}}
"""

def estimate_tokens(text: str) -> int:
    return len(text) // 2

def truncate_history(history: List[Dict[str, str]], current_message: str) -> List[Dict[str, str]]:
    total = estimate_tokens(SYSTEM_INSTRUCTION) + estimate_tokens(current_message)
    truncated = []
    for msg in reversed(history):
        msg_tokens = estimate_tokens(msg["content"])
        if total + msg_tokens > MAX_HISTORY_TOKENS:
            break
        truncated.insert(0, msg)
        total += msg_tokens
    return truncated

def call_model(history: List[Dict[str, str]], user_message: str) -> tuple[AssistantResponse, dict, float]:
    messages = [{"role": "system", "content": SYSTEM_INSTRUCTION}]
    messages.extend(truncate_history(history, user_message))
    messages.append({"role": "user", "content": user_message})

    start = time.time()
    try:
        response = client.beta.chat.completions.parse(
            model=MODEL,
            messages=messages,
            response_format=AssistantResponse,
            temperature=0.2,
        )
        elapsed = time.time() - start
        parsed = response.choices[0].message.parsed
        usage = {
            "prompt_tokens": response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
            "total_tokens": response.usage.total_tokens,
        }
        return parsed, usage, elapsed
    except APITimeoutError:
        raise RuntimeError("Час очікування вичерпано")
    except RateLimitError:
        raise RuntimeError("Перевищено ліміт запитів")
    except AuthenticationError:
        raise RuntimeError("Помилка автентифікації")
    except APIError as e:
        raise RuntimeError(f"Помилка сервісу: {str(e)}")