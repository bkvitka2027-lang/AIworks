import os
import time
import json
from dataclasses import dataclass, field

from dotenv import load_dotenv
from . import llm, tools
from .tools import Context, ToolResult

load_dotenv()

MAX_ROUNDS = int(os.getenv("TOOL_MAX_ROUNDS", "3"))


@dataclass
class ToolTrace:
    round: int
    name: str
    arguments: str
    status: str
    reason: str | None = None
    result: dict | list | str | None = None
    elapsed: float | None = None


@dataclass
class Answer:
    text: str
    calls: list[ToolTrace] = field(default_factory=list)
    rounds: int = 0
    stopped: str = "answer"
    model: str | None = None
    elapsed: dict = field(default_factory=dict)
    usage: dict | None = None


def answer(question: str, customer_id: str) -> Answer:
    ctx = Context(customer_id=customer_id)
    messages = llm.build_messages(question)
    tool_specs = tools.specs()

    calls = []
    total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    total_model_time = 0.0
    total_tools_time = 0.0
    rounds = 0
    final_text = ""

    for round_num in range(1, MAX_ROUNDS + 1):
        rounds = round_num
        
        try:
            resp = llm.chat(messages, tool_specs, tool_choice="auto")
        except llm.LLMError as e:
            return Answer(text=f"Вибачте, сталася технічна помилка: {e}", calls=calls, rounds=rounds, stopped="error", elapsed={"model": total_model_time, "tools": total_tools_time}, usage=total_usage)

        msg = resp["message"]
        total_model_time += resp["elapsed"]
        for k in total_usage:
            total_usage[k] += resp["usage"][k]

        messages.append(msg)

        if resp["finish_reason"] == "tool_calls" or msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                name = tc["function"]["name"]
                args_raw = tc["function"]["arguments"]
                
                t0 = time.time()
                res = tools.call(name, args_raw, ctx)
                tools_elapsed = time.time() - t0
                total_tools_time += tools_elapsed

                calls.append(ToolTrace(
                    round=round_num,
                    name=name,
                    arguments=args_raw,
                    status=res.status,
                    reason=res.reason,
                    result=res.content,
                    elapsed=tools_elapsed
                ))

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(res.content if res.status == "ok" else {"error": res.reason}, ensure_ascii=False)
                })
        else:
            final_text = msg.get("content", "")
            break
    else:
        messages.append({"role": "user", "content": "Дай відповідь на основі того, що вже є."})
        try:
            resp = llm.chat(messages, tool_specs, tool_choice="none")
            final_text = resp["message"].get("content", "")
            total_model_time += resp["elapsed"]
        except Exception:
            final_text = "Вибачте, не вдалося отримати відповідь. Спробуйте пізніше."
        return Answer(text=final_text, calls=calls, rounds=rounds, stopped="limit", model=MODEL if 'MODEL' in globals() else None, elapsed={"model": total_model_time, "tools": total_tools_time}, usage=total_usage)

    return Answer(
        text=final_text,
        calls=calls,
        rounds=rounds,
        stopped="answer",
        model=os.getenv("LLM_MODEL", "gemini-2.5-flash"),
        elapsed={"model": total_model_time, "tools": total_tools_time},
        usage=total_usage,
    )