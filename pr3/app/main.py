from pathlib import Path
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.llm import ask, LLMError

app = FastAPI(title="Помічник служби підтримки")
templates = Jinja2Templates(directory="app/templates")

def load_context() -> str:
    context_path = Path("context.md")
    if not context_path.exists():
        return "Правила магазину тимчасово недоступні."
    return context_path.read_text(encoding="utf-8")

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    # Виправлено: request передається першим аргументом
    return templates.TemplateResponse(request, "index.html")

@app.post("/ask", response_class=HTMLResponse)
async def handle_ask(request: Request, message: str = Form(...)):
    if not message.strip():
        # Виправлено: request передається першим аргументом, а словник - третім
        return templates.TemplateResponse(request, "index.html", {
            "error": "Будь ласка, введіть текст звернення.",
            "user_message": message
        })

    context = load_context()

    try:
        result = ask(message, context)
        return templates.TemplateResponse(request, "index.html", {
            "answer": result["answer"],
            "model": result["model"],
            "elapsed": result["elapsed_seconds"],
            "user_message": message
        })
    except LLMError as e:
        return templates.TemplateResponse(request, "index.html", {
            "error": e.message,
            "user_message": message
        }, status_code=e.status_code)