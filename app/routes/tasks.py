import asyncio
import json
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.db import get_db, SessionLocal
from app import models
from app.services.orchestrator import run_pipeline

router = APIRouter()

# In-memory per-task SSE queues. Sentinel None = stream finished.
_task_queues: dict[int, asyncio.Queue] = {}


class TaskSubmitRequest(BaseModel):
    raw_input: str


@router.post("/tasks/submit")
async def submit_task(
    body: TaskSubmitRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    task = models.Task(raw_input=body.raw_input)
    db.add(task)
    db.commit()
    db.refresh(task)

    q: asyncio.Queue = asyncio.Queue()
    _task_queues[task.id] = q

    background_tasks.add_task(_run_pipeline_bg, task.id, asyncio.get_event_loop())
    return {"task_id": task.id, "status": "processing"}


async def _run_pipeline_bg(task_id: int, loop: asyncio.AbstractEventLoop) -> None:
    db = SessionLocal()
    q = _task_queues[task_id]

    def emit(event: dict) -> None:
        loop.call_soon_threadsafe(q.put_nowait, event)

    try:
        task = db.query(models.Task).filter(models.Task.id == task_id).first()
        await asyncio.to_thread(run_pipeline, task, db, emit)
    except Exception:
        pass
    finally:
        db.close()
        loop.call_soon_threadsafe(q.put_nowait, None)  # sentinel


@router.get("/tasks/{task_id}/stream")
async def stream_task(task_id: int):
    q = _task_queues.get(task_id)

    async def generate():
        if q is None:
            yield f"data: {json.dumps({'type': 'error', 'message': 'No stream for this task'})}\n\n"
            return
        while True:
            event = await q.get()
            if event is None:
                yield "event: done\ndata: {}\n\n"
                _task_queues.pop(task_id, None)
                break
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(models.Task).filter(models.Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    decomposition = None
    if task.decomposition:
        try:
            decomposition = json.loads(task.decomposition)
        except (json.JSONDecodeError, ValueError):
            decomposition = task.decomposition

    decisions = (
        db.query(models.RoutingDecision)
        .filter(models.RoutingDecision.task_id == task_id)
        .order_by(models.RoutingDecision.created_at)
        .all()
    )
    responses = (
        db.query(models.AgentResponse)
        .filter(models.AgentResponse.task_id == task_id)
        .order_by(models.AgentResponse.created_at)
        .all()
    )

    def fmt_decision(d):
        agent = db.query(models.Agent).filter(models.Agent.id == d.chosen_agent_id).first()
        return {
            "id": d.id,
            "subtask_description": d.subtask_description,
            "agent_id": d.chosen_agent_id,
            "agent_name": agent.name if agent else "—",
            "score": d.score,
            "reasoning": d.reasoning,
            "created_at": d.created_at.isoformat(),
        }

    def fmt_response(r):
        agent = db.query(models.Agent).filter(models.Agent.id == r.agent_id).first()
        payload = None
        try:
            payload = json.loads(r.response_payload)
        except (json.JSONDecodeError, ValueError):
            payload = r.response_payload
        return {
            "id": r.id,
            "agent_id": r.agent_id,
            "agent_name": agent.name if agent else "—",
            "response": payload,
            "latency_ms": r.latency_ms,
            "created_at": r.created_at.isoformat(),
        }

    return {
        "id": task.id,
        "raw_input": task.raw_input,
        "classified_intent": task.classified_intent,
        "decomposition": decomposition,
        "status": task.status,
        "created_at": task.created_at.isoformat(),
        "routing_decisions": [fmt_decision(d) for d in decisions],
        "agent_responses": [fmt_response(r) for r in responses],
    }


@router.get("/tasks")
def list_tasks(db: Session = Depends(get_db)):
    tasks = db.query(models.Task).order_by(models.Task.created_at.desc()).limit(20).all()
    return [
        {
            "id": t.id,
            "raw_input": t.raw_input[:100],
            "classified_intent": t.classified_intent,
            "status": t.status,
            "created_at": t.created_at.isoformat(),
        }
        for t in tasks
    ]
