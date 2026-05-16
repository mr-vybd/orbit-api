from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.db import get_db
from app import models
from app.routes.partners import resolve_partner_from_token

router = APIRouter()


class AgentRegisterRequest(BaseModel):
    name: str
    capability_description: str
    mode: str  # "live" | "stub"
    endpoint_url: Optional[str] = None
    auth_header: Optional[str] = None
    system_prompt: Optional[str] = None


@router.post("/agents/register")
def register_agent(
    body: AgentRegisterRequest,
    authorization: str = Header(default=None),
    db: Session = Depends(get_db),
):
    if body.mode not in ("live", "stub"):
        raise HTTPException(status_code=400, detail="mode must be 'live' or 'stub'")
    if body.mode == "live" and not body.endpoint_url:
        raise HTTPException(status_code=400, detail="endpoint_url required for live mode")
    if body.mode == "stub" and not body.system_prompt:
        raise HTTPException(status_code=400, detail="system_prompt required for stub mode")

    partner = resolve_partner_from_token(authorization, db)

    agent = models.Agent(
        partner_id=partner.id,
        name=body.name,
        capability_description=body.capability_description,
        mode=body.mode,
        endpoint_url=body.endpoint_url,
        auth_header=body.auth_header,
        system_prompt=body.system_prompt,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)

    return {
        "agent_id": agent.id,
        "name": agent.name,
        "mode": agent.mode,
        "capability_description": agent.capability_description,
        "created_at": agent.created_at.isoformat(),
    }


@router.get("/agents")
def list_agents(db: Session = Depends(get_db)):
    agents = db.query(models.Agent).order_by(models.Agent.created_at.desc()).all()
    result = []
    for a in agents:
        partner = db.query(models.Partner).filter(models.Partner.id == a.partner_id).first()
        result.append({
            "id": a.id,
            "name": a.name,
            "capability_description": a.capability_description,
            "mode": a.mode,
            "partner": partner.name if partner else "—",
            "created_at": a.created_at.isoformat(),
        })
    return result


@router.get("/agents/{agent_id}/scorecard")
def agent_scorecard(agent_id: int, db: Session = Depends(get_db)):
    agent = db.query(models.Agent).filter(models.Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    decisions = db.query(models.RoutingDecision).filter(
        models.RoutingDecision.chosen_agent_id == agent_id
    ).all()
    responses = db.query(models.AgentResponse).filter(
        models.AgentResponse.agent_id == agent_id
    ).all()

    scores = [d.score for d in decisions if d.score is not None]
    latencies = [r.latency_ms for r in responses if r.latency_ms is not None]

    return {
        "agent_id": agent_id,
        "name": agent.name,
        "times_routed": len(decisions),
        "avg_routing_score": round(sum(scores) / len(scores), 2) if scores else None,
        "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else None,
    }
