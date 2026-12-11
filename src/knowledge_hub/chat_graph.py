"""A validated LangGraph supervisor dispatching bounded LangChain workers."""

import json
import re
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from knowledge_hub.assessment import calculate_estimate
from knowledge_hub.claims_data import get_claim, get_policy, load_json
from knowledge_hub.claims_service import lookup_policy_coverage, search_claim_documents
from knowledge_hub.settings import CHAT_MODEL


ToolName = Literal[
    "claim_lookup",
    "rate_card_estimate",
    "policy_lookup",
    "coverage_check",
    "document_retrieval",
]


class RequestPlan(BaseModel):
    """Fields the model extracts once before the graph runs any tools."""

    actions: list[ToolName] = Field(default_factory=list, max_length=5)
    claim_id: str | None = None
    damage_type: str | None = None
    vehicle_type: str | None = None
    severity: str | None = None
    policy_number: str | None = None
    document_query: str | None = None


class ChatState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    role: str
    plan: dict
    tool_results: dict
    pending_workers: list[str]
    completed_workers: list[str]
    next_worker: str | None


def _normalize(value: str) -> str:
    """Match natural labels like 'fire damage' to JSON's 'fire_damage'."""
    return value.strip().casefold().replace("-", "_").replace(" ", "_")


def _content_as_text(content: object) -> str:
    """Convert Gemini's text blocks to a normal string for the UI."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(item.get("text", "")) if isinstance(item, dict) else str(item)
            for item in content
            if not isinstance(item, dict) or "text" in item
        )
    return str(content)


def _claim_lookup(claim_id: str | None = None, damage_type: str | None = None) -> dict:
    """Find claims by exact ID or normalized damage type."""
    if not claim_id and not damage_type:
        return {"ok": False, "message": "Provide a claim ID or damage type."}
    claims = load_json("structured_data/claims.json")
    damage_type = _normalize(damage_type) if damage_type else None
    matches = [
        claim for claim in claims
        if (not claim_id or claim["claim_id"].casefold() == claim_id.strip().casefold())
        and (not damage_type or claim["damage_type"].casefold() == damage_type)
    ]
    return {"ok": bool(matches), "claims": matches}


def _rate_card_estimate(
    claim_id: str | None = None,
    damage_type: str | None = None,
    vehicle_type: str | None = None,
    severity: str | None = None,
) -> dict:
    """Calculate an estimate from a claim record or extracted fields."""
    claim = get_claim(claim_id) if claim_id else None
    if claim_id and claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}"}
    damage_type = damage_type or (claim or {}).get("damage_type")
    vehicle_type = vehicle_type or (claim or {}).get("vehicle_type")
    severity = severity or (claim or {}).get("severity")
    if not all((damage_type, vehicle_type, severity)):
        return {"ok": False, "message": "A claim ID or damage, vehicle, and severity details are required."}

    rate_card = load_json("structured_data/rate_card.json")
    vehicle_type = next(
        (value for value in rate_card["labour_rate_per_hour"] if value.casefold() == vehicle_type.strip().casefold()),
        vehicle_type,
    )
    severity = next(
        (value for value in rate_card["severity_multiplier"] if value.casefold() == severity.strip().casefold()),
        severity,
    )
    estimate = calculate_estimate(_normalize(damage_type), vehicle_type, severity)
    return {"ok": estimate.get("ok", False), "claim": claim, "estimate": estimate}


def _policy_lookup(policy_number: str) -> dict:
    """Read one policy record by its exact policy number."""
    policy = get_policy(policy_number.strip())
    return {"ok": policy is not None, "policy": policy}


def _coverage_check(claim_id: str) -> dict:
    """Apply the deterministic coverage rules to a claim."""
    claim = get_claim(claim_id.strip())
    if claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}"}
    coverage = lookup_policy_coverage(
        claim["policy_number"], claim["incident_date"], claim["damage_type"]
    )
    return {"ok": True, "claim": claim, "coverage": coverage}


def _extract_request(state: ChatState) -> dict:
    """Supervisor: extract a structured plan, then validate it in Python."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    model = ChatGoogleGenerativeAI(
        model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2
    ).with_structured_output(RequestPlan)
    instructions = (
        "Read the user's question and return a structured RequestPlan. Choose only the needed actions. "
        "Use claim_lookup for claim facts; rate_card_estimate for repair costs; policy_lookup for policy "
        "records; coverage_check for claim coverage; document_retrieval for policy/SOP PDF wording. "
        "Choose multiple actions when needed. Extract claim_id, policy_number, damage_type, vehicle_type, "
        "severity, and a focused document_query when present. Use damage labels like fire_damage. "
        "Do not answer the question; only extract the plan."
    )
    plan = model.invoke([
        SystemMessage(content=instructions),
        *state.get("messages", []),
    ])
    validated = _validate_plan(plan)
    return {
        "plan": validated,
        "pending_workers": validated["actions"],
        "completed_workers": [],
    }


def _validate_plan(plan: RequestPlan) -> dict:
    """Normalize and validate intents before the supervisor dispatches workers."""
    data = plan.model_dump()
    # Fixed order and deduplication make worker dispatch reproducible.
    order = [
        "claim_lookup", "rate_card_estimate", "policy_lookup",
        "coverage_check", "document_retrieval",
    ]
    actions = set(data["actions"])
    data["actions"] = [name for name in order if name in actions]
    data["claim_id"] = data["claim_id"].strip().upper() if data.get("claim_id") else None
    data["policy_number"] = data["policy_number"].strip().upper() if data.get("policy_number") else None
    data["damage_type"] = _normalize(data["damage_type"]) if data.get("damage_type") else None

    if data["claim_id"] and not re.fullmatch(r"CLM-\d{4}", data["claim_id"]):
        raise ValueError("The extracted claim ID is not valid.")
    if data["policy_number"] and not re.fullmatch(r"POLICY-\d{4}", data["policy_number"]):
        raise ValueError("The extracted policy number is not valid.")
    if "claim_lookup" in actions and not (data["claim_id"] or data["damage_type"]):
        raise ValueError("Claim lookup requires a claim ID or damage type.")
    if "rate_card_estimate" in actions and not data["claim_id"] and not all(
        data.get(key) for key in ("damage_type", "vehicle_type", "severity")
    ):
        raise ValueError("An estimate needs a claim ID or damage, vehicle, and severity.")
    if "policy_lookup" in actions and not data["policy_number"] and not (
        data["claim_id"] or data["damage_type"]
    ):
        raise ValueError("Policy lookup needs a policy number or claim identifier.")
    if "coverage_check" in actions and not (
        data["claim_id"] or data["damage_type"]
    ):
        raise ValueError("Coverage check needs a claim ID or damage type.")
    if "coverage_check" in actions and not data["claim_id"]:
        actions.add("claim_lookup")
    if "policy_lookup" in actions and not data["policy_number"]:
        actions.add("claim_lookup")
    data["actions"] = [name for name in order if name in actions]
    return data


def _supervisor(state: ChatState) -> dict:
    """Select the next worker from the validated, fixed-order intent plan."""
    if "plan" not in state:
        return _extract_request(state)
    pending = list(state.get("pending_workers", []))
    completed = set(state.get("completed_workers", []))
    next_worker = next((name for name in pending if name not in completed), None)
    return {"next_worker": next_worker}


def _dispatch(state: ChatState) -> str:
    if state.get("next_worker"):
        return state["next_worker"]
    completed = set(state.get("completed_workers", []))
    return next(
        (name for name in state.get("pending_workers", []) if name not in completed),
        "write_answer",
    )


def _worker_tool_output(agent_result: dict, tool_name: str) -> object:
    """Read the result emitted by the one tool available to a worker agent."""
    from langchain_core.messages import ToolMessage

    for message in reversed(agent_result.get("messages", [])):
        if isinstance(message, ToolMessage) and message.name == tool_name:
            try:
                return json.loads(message.content)
            except (TypeError, json.JSONDecodeError):
                return message.content
    return {"ok": False, "message": f"The {tool_name} worker did not call its tool."}


def _run_worker(state: ChatState, worker_name: str) -> dict:
    """Use a LangChain agent for one bounded worker/tool operation."""
    from langchain.agents import create_agent
    from langchain.agents.middleware import ToolCallLimitMiddleware
    from langchain_core.tools import StructuredTool
    from langchain_google_genai import ChatGoogleGenerativeAI

    plan = state["plan"]
    prior = state.get("tool_results", {})
    role = state.get("role", "claims_officer")
    question = str(state["messages"][-1].content)
    tool_fn = _worker_function(worker_name, plan, prior, question, role)
    tool = StructuredTool.from_function(
        func=tool_fn,
        name=worker_name,
        description=f"Run the validated {worker_name} operation using the extracted request fields.",
    )
    model = ChatGoogleGenerativeAI(
        model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2
    )
    # The LLM agent owns tool invocation; middleware permits one data operation.
    agent = create_agent(
        model=model,
        tools=[tool],
        system_prompt=(
            f"You are the {worker_name} specialist. Call your one available tool exactly once. "
            "Do not make up arguments, facts, or answers. Return the tool result briefly."
        ),
        middleware=[
            ToolCallLimitMiddleware(tool_name=worker_name, run_limit=1, exit_behavior="end")
        ],
    )
    try:
        output = agent.invoke(
            {"messages": [HumanMessage(content=f"Question: {question}\nValidated plan: {json.dumps(plan)}")]},
            config={"recursion_limit": 8},
        )
        result = _worker_tool_output(output, worker_name)
    except Exception as error:
        result = {"ok": False, "message": f"{worker_name} failed: {error}"}

    results = dict(prior)
    results[worker_name] = result
    completed = list(state.get("completed_workers", []))
    completed.append(worker_name)
    return {"tool_results": results, "completed_workers": completed}


def _worker_function(worker_name: str, plan: dict, prior: dict, question: str, role: str):
    """Bind each worker's tool to validated inputs and trusted role context."""
    claims = prior.get("claim_lookup", {}).get("claims", [])

    if worker_name == "claim_lookup":
        def run_claim_lookup() -> str:
            return json.dumps(_claim_lookup(plan.get("claim_id"), plan.get("damage_type")))
        return run_claim_lookup
    if worker_name == "rate_card_estimate":
        def run_rate_card_estimate() -> str:
            matches = claims
            results = (
                [_rate_card_estimate(claim_id=item["claim_id"]) for item in matches]
                if matches else
                [_rate_card_estimate(
                    plan.get("claim_id"), plan.get("damage_type"),
                    plan.get("vehicle_type"), plan.get("severity"),
                )]
            )
            return json.dumps(results)
        return run_rate_card_estimate
    if worker_name == "policy_lookup":
        def run_policy_lookup() -> str:
            numbers = {plan["policy_number"]} if plan.get("policy_number") else {
                item["policy_number"] for item in claims
            }
            results = [_policy_lookup(number) for number in sorted(numbers)]
            return json.dumps(results or [{
                "ok": False, "message": "A policy number or matching claim is required."
            }])
        return run_policy_lookup
    if worker_name == "coverage_check":
        def run_coverage_check() -> str:
            claim_ids = [plan["claim_id"]] if plan.get("claim_id") else [
                item["claim_id"] for item in claims
            ]
            results = [_coverage_check(claim_id) for claim_id in claim_ids]
            return json.dumps(results or [{
                "ok": False, "message": "A claim ID or matching claim is required."
            }])
        return run_coverage_check

    def run_document_retrieval() -> str:
        query = plan.get("document_query") or question
        try:
            result = search_claim_documents(query, role, top_k=5)
        except Exception as error:
            result = {"error": str(error)}
        return json.dumps(result)
    return run_document_retrieval


def _write_answer(state: ChatState) -> dict:
    """Turn the fixed tool results into a concise user-facing answer."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    model = ChatGoogleGenerativeAI(
        model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2
    )
    instructions = (
        "Answer the user's question using only the supplied tool results. Never invent values. "
        "If the results are empty or incomplete, say what information is missing. Cite PDF sources "
        "or JSON records only when they appear in the supplied results. Do not invent citation labels; "
        "the application will append source citations from the actual tool results. Keep the answer concise."
    )
    prompt = (
        f"User question: {state['messages'][-1].content}\n\n"
        f"Tool results:\n{json.dumps(state.get('tool_results', {}), default=str)}"
    )
    answer = model.invoke([SystemMessage(content=instructions), HumanMessage(content=prompt)])
    return {"messages": [answer]}


def _build_chat_graph():
    """Build a supervisor/worker graph with bounded LangChain tool agents."""
    graph = StateGraph(ChatState)
    graph.add_node("supervisor", _supervisor)
    for worker in (
        "claim_lookup", "rate_card_estimate", "policy_lookup",
        "coverage_check", "document_retrieval",
    ):
        graph.add_node(worker, lambda state, worker=worker: _run_worker(state, worker))
    graph.add_node("write_answer", _write_answer)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        _dispatch,
        {
            "claim_lookup": "claim_lookup",
            "rate_card_estimate": "rate_card_estimate",
            "policy_lookup": "policy_lookup",
            "coverage_check": "coverage_check",
            "document_retrieval": "document_retrieval",
            "write_answer": "write_answer",
        },
    )
    for worker in (
        "claim_lookup", "rate_card_estimate", "policy_lookup",
        "coverage_check", "document_retrieval",
    ):
        graph.add_edge(worker, "supervisor")
    graph.add_edge("write_answer", END)
    return graph.compile()


CHAT_GRAPH = _build_chat_graph()


def _sources_from_results(results: dict) -> list[dict]:
    """Build citations from the records actually returned by tools."""
    sources = []
    for document in results.get("document_retrieval", []):
        if isinstance(document, dict):
            sources.append({
                "source": document.get("document_id", "unknown"),
                "page": document.get("section", "unknown"),
            })
    for claim in results.get("claim_lookup", {}).get("claims", []):
        sources.append({"source": "claims.json", "page": claim["claim_id"]})
    for estimate in results.get("rate_card_estimate", []):
        claim = estimate.get("claim")
        if claim:
            sources.append({"source": "claims.json", "page": claim["claim_id"]})
        rate = estimate.get("estimate", {})
        if rate.get("rate_card_id"):
            sources.append({"source": "rate_card.json", "page": rate["rate_card_id"]})
    for policy_result in results.get("policy_lookup", []):
        policy = policy_result.get("policy") or {}
        if policy.get("policy_number"):
            sources.append({"source": "policies.json", "page": policy["policy_number"]})
    for coverage_result in results.get("coverage_check", []):
        claim = coverage_result.get("claim") or {}
        if claim:
            sources.extend([
                {"source": "claims.json", "page": claim["claim_id"]},
                {"source": "policies.json", "page": claim["policy_number"]},
            ])
        for rule_id in coverage_result.get("coverage", {}).get("rule_ids", []):
            sources.append({"source": "coverage_rules.json", "page": rule_id})

    unique = []
    seen = set()
    for source in sources:
        key = (source["source"], str(source["page"]))
        if key not in seen:
            seen.add(key)
            unique.append(source)
    return unique


def answer_chat(question: str, role: str = "claims_officer") -> dict:
    """Run the deterministic graph and return its answer and citations."""
    if not question.strip():
        raise ValueError("question cannot be empty")
    result = CHAT_GRAPH.invoke({
        "messages": [HumanMessage(content=question)],
        "role": role,
    })
    messages = result.get("messages", [])
    answer = _content_as_text(messages[-1].content) if messages else "I could not generate an answer."
    sources = _sources_from_results(result.get("tool_results", {}))
    # Add citations from actual tool results if the writer omitted them.
    missing = [source for source in sources if f"[{source['source']}" not in answer]
    if missing:
        citations = ", ".join(
            f"[{source['source']}, {source['page']}]"
            if source["source"].endswith(".json")
            else f"[{source['source']}, page {source['page']}]"
            for source in missing
        )
        answer = f"{answer.rstrip()}\n\nSources: {citations}"
    return {"answer": answer, "route": "deterministic_workflow", "sources": sources}
