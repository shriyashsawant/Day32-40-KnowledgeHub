"""A simple LangGraph flow: extract a request, run tools once, answer."""

import json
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
    """Ask the model for a structured plan; do not let it call tools."""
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
    return {"plan": plan.model_dump()}


def _save_result(state: ChatState, name: str, value: object) -> dict:
    """Keep each specialist's result in shared graph state."""
    results = dict(state.get("tool_results", {}))
    results[name] = value
    return {"tool_results": results}


def _claim_agent(state: ChatState) -> dict:
    """Look up claims when requested or needed by another specialist."""
    plan = state["plan"]
    actions = set(plan["actions"])
    needs_claim = bool(actions & {"claim_lookup", "rate_card_estimate", "coverage_check"})
    needs_linked_policy = "policy_lookup" in actions and not plan.get("policy_number")
    if not (needs_claim or needs_linked_policy) or not (plan.get("claim_id") or plan.get("damage_type")):
        return {}
    result = _claim_lookup(plan.get("claim_id"), plan.get("damage_type"))
    return _save_result(state, "claim_lookup", result)


def _rate_card_agent(state: ChatState) -> dict:
    """Calculate estimates from the claim specialist's results or plan fields."""
    if "rate_card_estimate" not in state["plan"]["actions"]:
        return {}
    plan = state["plan"]
    matches = state.get("tool_results", {}).get("claim_lookup", {}).get("claims", [])
    estimates = (
        [_rate_card_estimate(claim_id=claim["claim_id"]) for claim in matches]
        if matches else
        [_rate_card_estimate(
            plan.get("claim_id"), plan.get("damage_type"),
            plan.get("vehicle_type"), plan.get("severity"),
        )]
    )
    return _save_result(state, "rate_card_estimate", estimates)


def _policy_agent(state: ChatState) -> dict:
    """Look up explicit or claim-linked policy numbers."""
    if "policy_lookup" not in state["plan"]["actions"]:
        return {}
    plan = state["plan"]
    matches = state.get("tool_results", {}).get("claim_lookup", {}).get("claims", [])
    numbers = {plan["policy_number"]} if plan.get("policy_number") else {
        claim["policy_number"] for claim in matches
    }
    result = [_policy_lookup(number) for number in sorted(numbers)]
    if not result:
        result = [{"ok": False, "message": "A policy number or matching claim is required."}]
    return _save_result(state, "policy_lookup", result)


def _coverage_agent(state: ChatState) -> dict:
    """Check coverage for the requested or matched claims."""
    if "coverage_check" not in state["plan"]["actions"]:
        return {}
    plan = state["plan"]
    matches = state.get("tool_results", {}).get("claim_lookup", {}).get("claims", [])
    claim_ids = [plan["claim_id"]] if plan.get("claim_id") else [
        claim["claim_id"] for claim in matches
    ]
    result = [_coverage_check(claim_id) for claim_id in claim_ids]
    if not result:
        result = [{"ok": False, "message": "A claim ID or matching claim is required."}]
    return _save_result(state, "coverage_check", result)


def _document_agent(state: ChatState) -> dict:
    """Retrieve PDF evidence only when requested by the extracted plan."""
    if "document_retrieval" not in state["plan"]["actions"]:
        return {}
    plan = state["plan"]
    question = plan.get("document_query") or str(state["messages"][-1].content)
    try:
        results = search_claim_documents(
            question, state.get("role", "claims_officer"), top_k=5
        )
    except Exception as error:
        results = {"error": str(error)}
    return _save_result(state, "document_retrieval", results)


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
    """Connect specialist agents in a fixed sequence with no tool loop."""
    graph = StateGraph(ChatState)
    graph.add_node("extract_request", _extract_request)
    graph.add_node("claim_agent", _claim_agent)
    graph.add_node("rate_card_agent", _rate_card_agent)
    graph.add_node("policy_agent", _policy_agent)
    graph.add_node("coverage_agent", _coverage_agent)
    graph.add_node("document_agent", _document_agent)
    graph.add_node("write_answer", _write_answer)
    graph.add_edge(START, "extract_request")
    graph.add_edge("extract_request", "claim_agent")
    graph.add_edge("claim_agent", "rate_card_agent")
    graph.add_edge("rate_card_agent", "policy_agent")
    graph.add_edge("policy_agent", "coverage_agent")
    graph.add_edge("coverage_agent", "document_agent")
    graph.add_edge("document_agent", "write_answer")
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
