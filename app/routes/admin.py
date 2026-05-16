from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.db import get_db
from app import models

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/admin/db")
def db_overview(db: Session = Depends(get_db)):
    counts = {
        "partners": db.query(models.Partner).count(),
        "agents": db.query(models.Agent).count(),
        "tasks": db.query(models.Task).count(),
        "routing_decisions": db.query(models.RoutingDecision).count(),
        "agent_responses": db.query(models.AgentResponse).count(),
    }

    recent_routing = (
        db.query(models.RoutingDecision)
        .order_by(models.RoutingDecision.created_at.desc())
        .limit(5)
        .all()
    )
    recent_responses = (
        db.query(models.AgentResponse)
        .order_by(models.AgentResponse.created_at.desc())
        .limit(5)
        .all()
    )

    def fmt_routing(r):
        agent = db.query(models.Agent).filter(models.Agent.id == r.chosen_agent_id).first()
        return {
            "id": r.id,
            "task_id": r.task_id,
            "subtask": r.subtask_description[:80],
            "agent": agent.name if agent else "—",
            "score": r.score,
            "created_at": r.created_at.isoformat(),
        }

    def fmt_response(r):
        agent = db.query(models.Agent).filter(models.Agent.id == r.agent_id).first()
        return {
            "id": r.id,
            "task_id": r.task_id,
            "agent": agent.name if agent else "—",
            "latency_ms": r.latency_ms,
            "created_at": r.created_at.isoformat(),
        }

    return {
        "counts": counts,
        "recent_routing_decisions": [fmt_routing(r) for r in recent_routing],
        "recent_agent_responses": [fmt_response(r) for r in recent_responses],
    }
