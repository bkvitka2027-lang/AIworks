import os
import time

from dotenv import load_dotenv
from openai import OpenAI, APIError, APITimeoutError, RateLimitError, AuthenticationError

load_dotenv()

BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
API_KEY = os.getenv("LLM_API_KEY")
MODEL = os.getenv("LLM_MODEL", "gemini-2.5-flash")

TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0"))
MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "800"))
TIMEOUT = float(os.getenv("LLM_TIMEOUT", "30"))


class LLMError(Exception):
    pass


_client = None


def get_client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=API_KEY, base_url=BASE_URL, timeout=TIMEOUT)
    return _client


def build_messages(question: str) -> list[dict]:
    system_prompt = (
        "Ти — система розбору звернень клієнтів інтернет-магазину.\n"
        "Твоє завдання — уважно прочитати текст і витягти з нього дані у форматі JSON.\n"
        "ПРАВИЛА:\n"
        "1. Поле request_type має бути ВИКЛЮЧНО одним із цих англійських слів: return, cancel, status, other, unclear.\n"
        "2. Якщо клієнт згадує номер замовлення (наприклад, 10412), обов'язково вкажи його в полі order_id (тільки цифри).\n"
        "3. Якщо клієнт згадує назву товару (наприклад, 'робот-пилосос', 'навушники'), обов'язково вкажи її в полі product_name.\n"
        "4. Якщо клієнт вказує причину (наприклад, 'не підійшов за розміром', 'брак', 'пошкоджений'), вкажи її в полі reason.\n"
        "5. Якщо якогось поля немає в тексті, постав null.\n"
        "6. Поверни ТІЛЬКИ валідний JSON без markdown-обгорток."
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": question},
    ]


def chat(messages: list[dict], tools: list[dict], tool_choice: str = "auto") -> dict:
    client = get_client()
    start = time.time()
    try:
        kwargs = {
            "model": MODEL,
            "messages": messages,
            "temperature": TEMPERATURE,
            "max_tokens": MAX_TOKENS,
            "tool_choice": tool_choice,
        }
        if tools:
            kwargs["tools"] = tools
            
        response = client.chat.completions.create(**kwargs)
        elapsed = time.time() - start
    except APITimeoutError:
        raise LLMError("Час очікування моделі вичерпано")
    except RateLimitError:
        raise LLMError("Перевищено ліміт запитів до моделі")
    except AuthenticationError:
        raise LLMError("Помилка автентифікації (перевірте LLM_API_KEY у .env)")
    except APIError as e:
        raise LLMError(f"Помилка сервісу: {e}")

    msg = response.choices[0].message
    usage = {
        "prompt_tokens": response.usage.prompt_tokens,
        "completion_tokens": response.usage.completion_tokens,
        "total_tokens": response.usage.total_tokens,
    }
    return {
        "message": msg.model_dump(exclude_none=True),
        "finish_reason": response.choices[0].finish_reason,
        "model": MODEL,
        "elapsed": elapsed,
        "usage": usage,
    }