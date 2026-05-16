from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from app.db import Base


class Partner(Base):
    __tablename__ = "partners"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    token_hash = Column(String, nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Agent(Base):
    __tablename__ = "agents"
    id = Column(Integer, primary_key=True, index=True)
    partner_id = Column(Integer, ForeignKey("partners.id"), nullable=False)
    name = Column(String, nullable=False)
    capability_description = Column(Text, nullable=False)
    capability_embedding = Column(Text, nullable=True)  # JSON; reserved for vector use
    endpoint_url = Column(String, nullable=True)
    auth_header = Column(String, nullable=True)
    mode = Column(String, nullable=False)  # "live" | "stub"
    system_prompt = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True, index=True)
    raw_input = Column(Text, nullable=False)
    classified_intent = Column(String, nullable=True)
    decomposition = Column(Text, nullable=True)  # JSON
    status = Column(String, default="pending")  # pending | processing | complete | error
    created_at = Column(DateTime, default=datetime.utcnow)


class RoutingDecision(Base):
    __tablename__ = "routing_decisions"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    subtask_description = Column(Text, nullable=False)
    chosen_agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    score = Column(Float, nullable=True)
    reasoning = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AgentResponse(Base):
    __tablename__ = "agent_responses"
    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=True)
    response_payload = Column(Text, nullable=False)  # JSON
    latency_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
