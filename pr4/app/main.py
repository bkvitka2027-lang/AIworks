import os
from typing import Dict, List
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from schema import AssistantResponse
from llm import call_model

app = FastAPI()
templates = Jinja2Templates(directory="templates")

sessions: Dict[str, List[Dict[str, str]]] = {}

class ChatRequest(BaseModel):
    session_id: str
    message: str

class ChatResponse(BaseModel):
    answer_text: str
    topic: str
    based_on_rules: bool
    needs_clarification: bool
    escalate_to_operator: bool
    order_number: str | None
    model: str
    elapsed_seconds: float
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")

@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if req.session_id not in sessions:
        sessions[req.session_id] = []

    try:
        parsed, usage, elapsed = call_model(sessions[req.session_id], req.message)
    except RuntimeError as e:
        safe = AssistantResponse(
            answer_text="Вибачте, сталася технічна помилка. Спробуйте пізніше.",
            topic="unknown",
            based_on_rules=False,
            needs_clarification=False,
            escalate_to_operator=True,
            order_number=None,
        )
        sessions[req.session_id].append({"role": "user", "content": req.message})
        sessions[req.session_id].append({"role": "assistant", "content": safe.answer_text})
        raise HTTPException(status_code=503, detail=str(e))

    sessions[req.session_id].append({"role": "user", "content": req.message})
    sessions[req.session_id].append({"role": "assistant", "content": parsed.answer_text})

    return ChatResponse(
        answer_text=parsed.answer_text,
        topic=parsed.topic,
        based_on_rules=parsed.based_on_rules,
        needs_clarification=parsed.needs_clarification,
        escalate_to_operator=parsed.escalate_to_operator,
        order_number=parsed.order_number,
        model=os.getenv("MODEL_NAME", "gpt-4o-mini"),
        elapsed_seconds=round(elapsed, 2),
        prompt_tokens=usage["prompt_tokens"],
        completion_tokens=usage["completion_tokens"],
        total_tokens=usage["total_tokens"],
    )