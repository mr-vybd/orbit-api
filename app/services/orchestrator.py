import json
import time
import httpx
from typing import Callable
from anthropic import Anthropic
from sqlalchemy.orm import Session
from app import models

client = Anthropic()

Emitter = Callable[[dict], None]


def _ask(system: str, user: str) -> str:
    msg = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return msg.content[0].text.strip()


def classify_intent(raw_input: str) -> str:
    system = (
        "You are an intent classifier for a cross-border commerce platform. "
        "Classify the user's request into exactly one of these categories: "
        "compliance, logistics, finance, marketing, sourcing, other. "
        "Return only the single word category, nothing else."
    )
    result = _ask(system, raw_input)
    valid = {"compliance", "logistics", "finance", "marketing", "sourcing", "other"}
    return result.lower() if result.lower() in valid else "other"


def decompose_task(raw_input: str, intent: str) -> list[dict]:
    system = (
        "You are a task decomposer for a cross-border commerce orchestrator. "
        "Break the user's request into 1 to 3 concrete sub-tasks. "
        "For each sub-task, identify the capability domain needed. "
        "Return a JSON array with objects: {subtask, capability}. "
        "Example: [{\"subtask\": \"Classify HS code for cotton towels\", \"capability\": \"compliance\"}]. "
        "Return only valid JSON, no markdown, no explanation."
    )
    raw = _ask(system, f"Intent: {intent}\nRequest: {raw_input}")
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return parsed
    except (json.JSONDecodeError, ValueError):
        pass
    return [{"subtask": raw_input, "capability": intent}]


def route_subtask(subtask: str, capability: str, agents: list[models.Agent]) -> dict:
    if not agents:
        return {"agent_id": None, "score": 0.0, "reasoning": "No agents registered."}

    agent_list = "\n".join(
        f"- ID {a.id}: {a.name} | {a.capability_description}" for a in agents
    )
    system = (
        "You are a routing engine for an AI agent marketplace. "
        "Given a sub-task and a list of registered agents, pick the best agent. "
        "Return JSON: {\"agent_id\": <int>, \"score\": <float 0-1>, \"reasoning\": <string>}. "
        "Return only valid JSON, no markdown."
    )
    prompt = f"Sub-task: {subtask}\nCapability needed: {capability}\n\nAgents:\n{agent_list}"
    raw = _ask(system, prompt)
    try:
        parsed = json.loads(raw)
        return {
            "agent_id": int(parsed.get("agent_id", agents[0].id)),
            "score": float(parsed.get("score", 0.5)),
            "reasoning": str(parsed.get("reasoning", "")),
        }
    except (json.JSONDecodeError, ValueError, TypeError):
        return {"agent_id": agents[0].id, "score": 0.5, "reasoning": "Fallback routing."}


def execute_stub(agent: models.Agent, subtask: str) -> tuple[str, int]:
    system = agent.system_prompt or "You are a helpful specialist agent."
    start = time.monotonic()
    result = _ask(system, subtask)
    latency_ms = int((time.monotonic() - start) * 1000)
    return result, latency_ms


def execute_live(agent: models.Agent, subtask: str) -> tuple[str, int]:
    headers = {"Content-Type": "application/json"}
    if agent.auth_header:
        headers["Authorization"] = agent.auth_header
    start = time.monotonic()
    try:
        resp = httpx.post(
            agent.endpoint_url,
            json={"subtask": subtask},
            headers=headers,
            timeout=15.0,
        )
        latency_ms = int((time.monotonic() - start) * 1000)
        resp.raise_for_status()
        data = resp.json()
        text = data.get("response") or data.get("answer") or data.get("result") or str(data)
        return text, latency_ms
    except Exception as e:
        latency_ms = int((time.monotonic() - start) * 1000)
        return f"[live agent error: {e}]", latency_ms


def aggregate_responses(raw_input: str, responses: list[dict]) -> str:
    parts = "\n\n".join(
        f"Agent: {r['agent_name']}\nSubtask: {r['subtask']}\nResponse: {r['response']}"
        for r in responses
    )
    system = (
        "You are a response aggregator for a cross-border commerce platform. "
        "Combine the specialist agent responses below into a single, clear, unified answer "
        "for the brand. Attribute key facts to their source agents. Be concise and actionable."
    )
    return _ask(system, f"Original request: {raw_input}\n\nAgent responses:\n{parts}")


def run_pipeline(task: models.Task, db: Session, emit: Emitter | None = None) -> None:
    def _emit(event: dict) -> None:
        if emit:
            emit(event)

    _emit({"type": "connecting", "message": "Initializing pipeline"})
    task.status = "processing"
    db.commit()

    try:
        # Step 1 — classify
        _emit({"type": "classifying", "message": "Classifying intent"})
        intent = classify_intent(task.raw_input)
        task.classified_intent = intent
        db.commit()
        _emit({"type": "classified", "intent": intent})

        # Step 2 — decompose
        _emit({"type": "decomposing", "message": "Decomposing into sub-tasks"})
        subtasks = decompose_task(task.raw_input, intent)
        task.decomposition = json.dumps(subtasks)
        db.commit()
        _emit({"type": "decomposed", "subtasks": subtasks})

        agents = db.query(models.Agent).all()
        collected_responses = []

        for i, item in enumerate(subtasks):
            subtask_text = item.get("subtask", task.raw_input)
            capability = item.get("capability", intent)

            # Step 3 — route
            _emit({"type": "routing", "index": i, "subtask": subtask_text, "capability": capability})
            routing = route_subtask(subtask_text, capability, agents)
            chosen_agent_id = routing["agent_id"]

            chosen_agent = db.query(models.Agent).filter(
                models.Agent.id == chosen_agent_id
            ).first() if chosen_agent_id else None

            decision = models.RoutingDecision(
                task_id=task.id,
                subtask_description=subtask_text,
                chosen_agent_id=chosen_agent_id,
                score=routing["score"],
                reasoning=routing["reasoning"],
            )
            db.add(decision)
            db.commit()

            _emit({
                "type": "routed",
                "index": i,
                "subtask": subtask_text,
                "agent_name": chosen_agent.name if chosen_agent else "—",
                "agent_id": chosen_agent_id,
                "score": routing["score"],
                "reasoning": routing["reasoning"],
            })

            # Step 4 — execute
            if chosen_agent:
                _emit({
                    "type": "executing",
                    "index": i,
                    "agent_name": chosen_agent.name,
                    "mode": chosen_agent.mode,
                })
                if chosen_agent.mode == "live":
                    response_text, latency_ms = execute_live(chosen_agent, subtask_text)
                else:
                    response_text, latency_ms = execute_stub(chosen_agent, subtask_text)
                agent_name = chosen_agent.name
            else:
                response_text = "No suitable agent found for this sub-task."
                latency_ms = 0
                agent_name = "—"

            ar = models.AgentResponse(
                task_id=task.id,
                agent_id=chosen_agent_id,
                response_payload=json.dumps({"response": response_text}),
                latency_ms=latency_ms,
            )
            db.add(ar)
            db.commit()

            _emit({
                "type": "response",
                "index": i,
                "agent_name": agent_name,
                "response": response_text,
                "latency_ms": latency_ms,
            })

            collected_responses.append({
                "agent_name": agent_name,
                "subtask": subtask_text,
                "response": response_text,
            })

        # Step 5 — aggregate
        _emit({"type": "aggregating", "message": "Synthesizing final answer"})
        final = aggregate_responses(task.raw_input, collected_responses)
        task.decomposition = json.dumps({"subtasks": subtasks, "final_answer": final})
        task.status = "complete"
        db.commit()

        _emit({"type": "complete", "final_answer": final})

    except Exception as e:
        task.status = "error"
        task.decomposition = json.dumps({"error": str(e)})
        db.commit()
        _emit({"type": "error", "message": str(e)})
        raise
