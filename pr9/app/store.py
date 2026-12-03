import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from dataclasses import asdict

from .state import Run

RUNS_DIR = Path(os.getenv("RUNS_DIR", "runs"))
RUNS_DIR.mkdir(exist_ok=True)


def create_run(customer_id: str, text: str) -> Run:
    run_id = uuid.uuid4().hex[:12]
    now = datetime.now().isoformat()
    run = Run(
        run_id=run_id,
        customer_id=customer_id,
        text=text,
        created_at=now,
        updated_at=now,
    )
    save_run(run)
    return run


def save_run(run: Run) -> None:
    run.updated_at = datetime.now().isoformat()
    path = RUNS_DIR / f"{run.run_id}.json"
    tmp_path = path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(asdict(run), f, ensure_ascii=False, indent=2, default=str)
    tmp_path.replace(path)


def load_run(run_id: str) -> Run | None:
    path = RUNS_DIR / f"{run_id}.json"
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    from .state import Step
    steps = [Step(**s) for s in data.get("steps", [])]
    data["steps"] = steps
    
    return Run(**data)


def list_runs(status: str | None = None) -> list[Run]:
    runs = []
    for path in RUNS_DIR.glob("*.json"):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        if status and data.get("status") != status:
            continue

        from .state import Step
        steps = [Step(**s) for s in data.get("steps", [])]
        data["steps"] = steps
        
        runs.append(Run(**data))
    
    runs.sort(key=lambda r: r.updated_at or "", reverse=True)
    return runs