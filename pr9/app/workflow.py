import os
import time
import json
import re
from datetime import datetime

from . import llm, tools
from .schema import validate, request_schema
from .state import Run, Step
from .store import save_run, create_run, load_run


WORKFLOW_MAX_STEPS = int(os.getenv("WORKFLOW_MAX_STEPS", "10"))
WORKFLOW_TIMEOUT = int(os.getenv("WORKFLOW_TIMEOUT", "60"))
WORKFLOW_TOKEN_BUDGET = int(os.getenv("WORKFLOW_TOKEN_BUDGET", "5000"))


def limits() -> dict:
    return {
        "max_steps": WORKFLOW_MAX_STEPS,
        "timeout": WORKFLOW_TIMEOUT,
        "token_budget": WORKFLOW_TOKEN_BUDGET,
    }


def _add_step(run: Run, name: str, kind: str, status: str, detail: str = None, input_data=None, output_data=None, elapsed=None, usage=None):
    step = Step(
        n=len(run.steps) + 1,
        name=name,
        kind=kind,
        status=status,
        detail=detail,
        input=input_data,
        output=output_data,
        elapsed=elapsed,
        usage=usage,
        at=datetime.now().isoformat(),
    )
    run.steps.append(step)
    save_run(run)
    return step


def start(text: str, customer_id: str) -> Run:
    run = create_run(customer_id, text)
    return process_run(run.run_id)


def process_run(run_id: str) -> Run:
    run = load_run(run_id)
    if run is None:
        raise ValueError("Run not found")

    ctx = tools.Context(customer_id=run.customer_id)
    start_time = time.time()

    def check_limits():
        if len(run.steps) >= WORKFLOW_MAX_STEPS:
            return "max_steps"
        if time.time() - start_time > WORKFLOW_TIMEOUT:
            return "timeout"
        total_tokens = sum((s.usage or {}).get("total_tokens", 0) for s in run.steps)
        if total_tokens > WORKFLOW_TOKEN_BUDGET:
            return "token_budget"
        return None

    if not run.route:
        limit = check_limits()
        if limit:
            run.status = "stopped"
            run.stopped = limit
            save_run(run)
            return run

        messages = [
            {"role": "system", "content": "Ти — система розбору звернень. Поверни JSON згідно зі схемою."},
            {"role": "user", "content": f"Звернення клієнта: {run.text}"},
        ]
        try:
            resp = llm.chat(messages, tools=[], tool_choice="none")
            raw = resp["message"].get("content", "")
            parsed = validate(raw)
            
            if not parsed.get("order_id"):
                match = re.search(r'\b\d{4,6}\b', run.text)
                if match:
                    parsed["order_id"] = match.group(0)

            _add_step(run, "parse", "model", "ok", output_data=parsed, elapsed=resp["elapsed"], usage=resp["usage"])
            
            route_raw = str(parsed.get("request_type", "")).lower()
            if "return" in route_raw or "поверн" in route_raw:
                run.route = "return"
            elif "cancel" in route_raw or "скасув" in route_raw:
                run.route = "cancel"
            elif "status" in route_raw or "стан" in route_raw:
                run.route = "status"
            elif "other" in route_raw or "інше" in route_raw:
                run.route = "other"
            else:
                run.route = "unclear"

            run.data["parsed"] = parsed
        except Exception as e:
            _add_step(run, "parse", "model", "error", detail=str(e))
            run.status = "needs_info"
            run.reply = "Вибачте, не вдалося зрозуміти ваше звернення. Спробуйте переформулювати."
            save_run(run)
            return run

    parsed = run.data.get("parsed", {})
    order_id = parsed.get("order_id")
    
    if run.route in ("return", "cancel", "status") and not order_id:
        run.status = "needs_info"
        run.reply = "Будь ласка, вкажіть номер замовлення."
        _add_step(run, "check", "code", "needs_info", detail="Не вказано номер замовлення")
        save_run(run)
        return run

    if run.route in ("return", "cancel", "status") and order_id:
        limit = check_limits()
        if limit:
            run.status = "stopped"
            run.stopped = limit
            save_run(run)
            return run

        t0 = time.time()
        res = tools.call("get_order_status", json.dumps({"order_id": order_id}), ctx)
        
        if res.status != "ok":
            _add_step(run, "fetch_order", "tool", "error", detail=res.reason)
            run.status = "done"
            run.reply = f"На жаль, замовлення {order_id} не знайдено."
            save_run(run)
            return run

        _add_step(run, "fetch_order", "tool", "ok", output_data=res.content, elapsed=time.time() - t0)
        run.data["order"] = res.content

    if run.route == "status":
        order = run.data["order"]
        run.status = "done"
        run.reply = f"Ваше замовлення {order['order_id']} має статус: {order['status_label']}."
        _add_step(run, "route", "code", "done", detail="status")
        save_run(run)
        return run

    if run.route == "cancel":
        order = run.data["order"]
        if order["status"] != "preparing":
            run.status = "done"
            run.reply = "На жаль, це замовлення вже не можна скасувати."
            _add_step(run, "route", "code", "done", detail="cannot cancel")
            save_run(run)
            return run
        
        run.pending = {
            "summary": f"Скасування замовлення {order_id}",
            "tool": "cancel_order",
            "arguments": {"order_id": order_id},
            "grounds": "Клієнт попросив скасувати замовлення",
        }
        run.status = "awaiting_approval"
        _add_step(run, "route", "code", "waiting", detail="awaiting approval")
        save_run(run)
        return run

    if run.route == "return":
        order = run.data["order"]
        product_name = parsed.get("product_name")
        reason_raw = (parsed.get("reason") or "").lower()
        
        if not reason_raw:
            run.status = "needs_info"
            run.reply = "Вкажіть, будь ласка, причину повернення."
            _add_step(run, "route", "code", "needs_info", detail="no reason")
            save_run(run)
            return run

        if "дефект" in reason_raw or "брак" in reason_raw or "не працює" in reason_raw:
            reason = "defect"
        elif "пошкодж" in reason_raw or "розбит" in reason_raw:
            reason = "damaged"
        elif "не той" in reason_raw or "переплут" in reason_raw:
            reason = "wrong_item"
        else:
            reason = "not_suitable"

        sku = None
        items = order.get("items", [])
        if product_name:
            for item in items:
                if product_name.lower() in item["name"].lower():
                    sku = item["sku"]
                    break
        if not sku and len(items) == 1:
            sku = items[0]["sku"]
        if not sku and items:
            sku = items[0]["sku"]

        if not sku:
            run.status = "needs_info"
            run.reply = "Який саме товар ви хочете повернути?"
            _add_step(run, "route", "code", "needs_info", detail="no sku")
            save_run(run)
            return run

        run.pending = {
            "summary": f"Повернення товару {sku} із замовлення {order_id}",
            "tool": "create_return_request",
            "arguments": {"order_id": order_id, "sku": sku, "reason": reason, "quantity": 1},
            "grounds": f"Причина: {reason_raw}",
        }
        run.status = "awaiting_approval"
        _add_step(run, "route", "code", "waiting", detail="awaiting approval")
        save_run(run)
        return run

    run.status = "handed_off"
    run.reply = "Ваше звернення передано оператору."
    _add_step(run, "route", "code", "handed_off", detail="other")
    save_run(run)
    return run


def resume(run_id: str, approved: bool, comment: str = "") -> Run:
    return approve_run(run_id, approved, comment)


def approve_run(run_id: str, approved: bool, comment: str = "") -> Run:
    run = load_run(run_id)
    if run is None:
        raise ValueError("Run not found")
    if run.status != "awaiting_approval":
        raise ValueError("Run is not awaiting approval")

    ctx = tools.Context(customer_id=run.customer_id)
    run.decision = {"approved": approved, "comment": comment, "at": datetime.now().isoformat()}

    if not approved:
        run.status = "rejected"
        run.reply = f"На жаль, вашу заявку відхилено. {comment}"
        _add_step(run, "approval", "human", "rejected", detail=comment)
        save_run(run)
        return run

    pending = run.pending
    if pending:
        t0 = time.time()
        res = tools.call(pending["tool"], json.dumps(pending["arguments"]), ctx)
        if res.status == "ok":
            run.status = "done"
            run.reply = f"Заявку успішно оформлено: {pending['summary']}"
            _add_step(run, "execute", "tool", "ok", output_data=res.content, elapsed=time.time() - t0)
        else:
            run.status = "failed"
            run.reply = f"Не вдалося виконати дію: {res.reason}"
            _add_step(run, "execute", "tool", "error", detail=res.reason)
    
    save_run(run)
    return run