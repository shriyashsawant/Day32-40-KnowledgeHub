"""LLM-led LangGraph chat with five small, typed data-access tools."""

import json
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from knowledge_hub.claims_data import get_claim, get_policy, load_json
from knowledge_hub.claims_service import lookup_policy_coverage, search_claim_documents
from knowledge_hub.assessment import calculate_estimate
from knowledge_hub.settings import CHAT_MODEL


class ChatState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    role: str
    tool_rounds: int


# Avoid an unbounded model/tool cycle if the model keeps retrying.
MAX_TOOL_ROUNDS = 3


# These schemas tell the model exactly which fields each tool needs.
class SearchInput(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class ClaimLookupInput(BaseModel):
    claim_id: str | None = Field(default=None, min_length=1, max_length=32)
    damage_type: str | None = Field(default=None, min_length=1, max_length=80)


class RateCardEstimateInput(BaseModel):
    claim_id: str | None = Field(default=None, min_length=1, max_length=32)
    damage_type: str | None = Field(default=None, min_length=1, max_length=80)
    vehicle_type: str | None = Field(default=None, min_length=1, max_length=40)
    severity: str | None = Field(default=None, min_length=1, max_length=40)


class PolicyLookupInput(BaseModel):
    policy_number: str = Field(min_length=1, max_length=32)


class CoverageInput(BaseModel):
    claim_id: str = Field(min_length=1, max_length=32)


def _content_as_text(content: object) -> str:
    """Normalize Gemini string or multimodal text-block content for the API."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
            if not isinstance(part, dict) or "text" in part
        )
    return str(content)


def _role_allowed(role: str) -> bool:
    return role.strip().lower() in {"claims_officer", "claims_reviewer", "reviewer", "auditor"}


def _document_search(question: str, role: str) -> list[dict]:
    return search_claim_documents(question, role, top_k=5)


def _normalize(value: str) -> str:
    """Make simple labels like 'fire damage' match JSON value 'fire_damage'."""
    return value.strip().casefold().replace("-", "_").replace(" ", "_")


def _claim_lookup_tool(claim_id: str | None = None, damage_type: str | None = None) -> dict:
    """Find sample claims using fields extracted by the model."""
    if not claim_id and not damage_type:
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "Provide claim_id or damage_type."}
    # Match structured fields exactly after normalizing spaces and hyphens.
    claims = load_json("structured_data/claims.json")
    damage_type = _normalize(damage_type) if damage_type else None
    matches = [
        claim for claim in claims
        if (not claim_id or claim["claim_id"].casefold() == claim_id.strip().casefold())
        and (not damage_type or claim["damage_type"].casefold() == damage_type)
    ]
    return {"ok": bool(matches), "claims": matches}


def _rate_card_estimate_tool(
    claim_id: str | None = None,
    damage_type: str | None = None,
    vehicle_type: str | None = None,
    severity: str | None = None,
) -> dict:
    """Use a claim record or typed fields to calculate an estimate."""
    # A claim ID supplies the damage, vehicle, and severity from structured data.
    claim = get_claim(claim_id) if claim_id else None
    if claim_id and claim is None:
        return {"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": f"No claim found for {claim_id}"}
    damage_type = damage_type or (claim or {}).get("damage_type")
    vehicle_type = vehicle_type or (claim or {}).get("vehicle_type")
    severity = severity or (claim or {}).get("severity")
    rate_card = load_json("structured_data/rate_card.json")
    damage_type = _normalize(damage_type) if damage_type else None
    vehicle_type = next(
        (value for value in rate_card["labour_rate_per_hour"] if value.casefold() == (vehicle_type or "").strip().casefold()),
        vehicle_type,
    )
    severity = next(
        (value for value in rate_card["severity_multiplier"] if value.casefold() == (severity or "").strip().casefold()),
        severity,
    )
    missing = [
        name for name, value in (
            ("damage_type", damage_type),
            ("vehicle_type", vehicle_type),
            ("severity", severity),
        ) if not value
    ]
    if missing:
        return {"ok": False, "error_code": "MISSING_ESTIMATE_FIELDS", "missing_fields": missing}
    estimate = calculate_estimate(damage_type, vehicle_type, severity)
    return {
        "ok": estimate.get("ok", False),
        "claim": claim,
        "estimate": estimate,
        "notice": "Indicative training-only estimate; not a final quotation or repair authorization.",
    }


def _policy_lookup_tool(policy_number: str) -> dict:
    """Read a structured policy record by exact policy number."""
    # Policy facts come from JSON, not model-generated answers or PDF search.
    policy = get_policy(policy_number.strip())
    return {"ok": policy is not None, "policy": policy}


def _coverage_check_tool(claim_id: str) -> dict:
    """Apply structured policy dates and coverage rules to a claim."""
    # Resolve the claim first, then apply the same deterministic service as review.
    claim = get_claim(claim_id.strip())
    if claim is None:
        return {"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": f"No claim found for {claim_id}"}
    result = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
    return {"ok": True, "claim": claim, "coverage": result}


def _build_tools(role: str) -> dict[str, StructuredTool]:
    # Keep the tool list small and apply the role when searching documents.
    if not _role_allowed(role):
        raise PermissionError("This role is not authorized to access the synthetic claims assistant.")
    return {
        "document_retrieval": StructuredTool.from_function(
            func=lambda question: _document_search(question, role),
            name="document_retrieval",
            description="Search indexed policy and SOP PDFs; cite document_id and page/section. Use for policy wording and procedures.",
            args_schema=SearchInput,
        ),
        "claim_lookup": StructuredTool.from_function(
            func=_claim_lookup_tool,
            name="claim_lookup",
            description="Read claim records from claims.json by exact claim_id or extracted damage_type. Use for claim facts and linked policy numbers.",
            args_schema=ClaimLookupInput,
        ),
        "rate_card_estimate": StructuredTool.from_function(
            func=_rate_card_estimate_tool,
            name="rate_card_estimate",
            description="Calculate an indicative repair estimate using claim_id, or extracted damage_type, vehicle_type, and severity.",
            args_schema=RateCardEstimateInput,
        ),
        "policy_lookup": StructuredTool.from_function(
            func=_policy_lookup_tool,
            name="policy_lookup",
            description="Read policy type, dates, status, deductible, and insured value from policies.json by exact policy_number.",
            args_schema=PolicyLookupInput,
        ),
        "coverage_check": StructuredTool.from_function(
            func=_coverage_check_tool,
            name="coverage_check",
            description="Check dates, policy type, and coverage rules for an exact claim_id using structured JSON. This is deterministic training guidance, not a final decision.",
            args_schema=CoverageInput,
        ),
    }


def _agent(state: ChatState) -> dict:
    from langchain_google_genai import ChatGoogleGenerativeAI

    role = state.get("role", "claims_officer")
    if not _role_allowed(role):
        return {"messages": [AIMessage(content="This role is not authorized for this claims knowledge assistant.")]}
    tool_map = _build_tools(role)
    tools = list(tool_map.values())
    model = ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2).bind_tools(tools)
    # The model interprets the question and decides which tools to call.
    instructions = (
        "You are KnowledgeHub, a synthetic insurance training assistant. All data is fictional. "
        "Understand the user's complete request, extract the required structured fields, and choose from these "
        "five tools: claim_lookup reads claims.json; rate_card_estimate calculates from the JSON rate card; "
        "policy_lookup reads policies.json; coverage_check applies the JSON coverage rules; document_retrieval "
        "searches policy/SOP PDFs. There is no keyword intent router. Extract typed arguments from the user's "
        "request and call more than one tool when needed. Damage types use labels such as fire_damage; spaces "
        "and hyphens are accepted too. After receiving a tool result, use it to answer instead of repeating "
        "the same call. Use tool results for factual "
        "answers; do not invent claim details, costs, policies, or citations. For factual questions, call the "
        "appropriate tool(s). If required estimate fields are missing, ask the user rather than guessing. "
        "Cite PDF evidence as [document_id, page/section] and structured data as [filename, record ID]. "
        "State clearly when the records do not contain a requested value."
    )
    response = model.invoke([SystemMessage(content=instructions), *state.get("messages", [])])
    return {"messages": [response]}


def _after_agent(state: ChatState) -> str:
    last = state.get("messages", [])[-1] if state.get("messages") else None
    if not isinstance(last, AIMessage) or not last.tool_calls:
        return "end"
    if state.get("tool_rounds", 0) >= MAX_TOOL_ROUNDS:
        return "tool_limit"
    return "execute_tools"


def _execute_tools(state: ChatState) -> dict:
    from langchain_core.messages import ToolMessage

    # Only execute tools from the fixed application allow-list.
    role = state.get("role", "claims_officer")
    tools = _build_tools(role)
    allowed_tools = set(tools)
    last = state["messages"][-1]
    results = []
    for call in last.tool_calls:
        name = call.get("name", "")
        if name not in allowed_tools:
            result = {"error": "Unknown tool."}
        else:
            try:
                result = tools[name].invoke(call.get("args", {}))
            except Exception as error:
                result = {"error": str(error)}
        results.append(ToolMessage(content=json.dumps(result, default=str), name=name, tool_call_id=call["id"]))
    return {"messages": results, "tool_rounds": state.get("tool_rounds", 0) + 1}


def _tool_limit_response(state: ChatState) -> dict:
    """Give the user a useful fallback instead of raising a recursion error."""
    return {"messages": [AIMessage(content="I couldn't complete that lookup after several tool attempts. Please try a claim ID or a more specific question.")]}


def _build_chat_graph():
    # The model chooses tools; the graph only runs and returns their results.
    graph = StateGraph(ChatState)
    graph.add_node("agent", _agent)
    graph.add_node("execute_tools", _execute_tools)
    graph.add_node("tool_limit", _tool_limit_response)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", _after_agent, {
        "execute_tools": "execute_tools",
        "tool_limit": "tool_limit",
        "end": END,
    })
    graph.add_edge("execute_tools", "agent")
    graph.add_edge("tool_limit", END)
    return graph.compile()


CHAT_GRAPH = _build_chat_graph()


def answer_chat(question: str, role: str = "claims_officer") -> dict:
    """Run one API chat turn and return answer, route, and cited sources."""
    if not question.strip():
        raise ValueError("question cannot be empty")
    result = CHAT_GRAPH.invoke(
        {"messages": [HumanMessage(content=question)], "role": role},
        config={"recursion_limit": 16},
    )
    messages = result.get("messages", [])
    answer = _content_as_text(messages[-1].content) if messages else "I could not generate an answer."
    sources = []
    for message in messages:
        if not isinstance(message, ToolMessage):
            continue
        try:
            tool_result = json.loads(message.content)
        except (TypeError, json.JSONDecodeError):
            continue
        if message.name == "document_retrieval":
            try:
                sources.extend(
                    {
                        "source": item.get("document_id", "unknown"),
                        "page": item.get("section", "unknown"),
                    }
                    for item in tool_result
                    if isinstance(item, dict)
                )
            except (TypeError, json.JSONDecodeError):
                continue
        elif message.name == "claim_lookup":
            for claim in tool_result.get("claims", []):
                sources.append({"source": "claims.json", "page": claim["claim_id"]})
        elif message.name == "rate_card_estimate":
            claim = tool_result.get("claim")
            if claim:
                sources.append({"source": "claims.json", "page": claim["claim_id"]})
            estimate = tool_result.get("estimate", {})
            if estimate.get("rate_card_id"):
                sources.append({"source": "rate_card.json", "page": estimate["rate_card_id"]})
        elif message.name == "policy_lookup":
            policy = tool_result.get("policy") or {}
            if policy.get("policy_number"):
                sources.append({"source": "policies.json", "page": policy["policy_number"]})
        elif message.name == "coverage_check":
            claim = tool_result.get("claim") or {}
            if claim:
                sources.extend([
                    {"source": "claims.json", "page": claim["claim_id"]},
                    {"source": "policies.json", "page": claim["policy_number"]},
                ])
            for rule_id in tool_result.get("coverage", {}).get("rule_ids", []):
                sources.append({"source": "coverage_rules.json", "page": rule_id})
    unique_sources = []
    seen_sources = set()
    for source in sources:
        key = (source["source"], str(source["page"]))
        if key not in seen_sources:
            seen_sources.add(key)
            unique_sources.append(source)
    sources = unique_sources
    missing_citations = [
        source for source in sources
        if f"[{source['source']}" not in answer
    ]
    if missing_citations:
        citations = ", ".join(
            f"[{source['source']}, {source['page']}]" if source["source"].endswith(".json")
            else f"[{source['source']}, page {source['page']}]"
            for source in missing_citations
        )
        answer = f"{answer.rstrip()}\n\nSources: {citations}"
    return {"answer": answer, "route": "tool_agent", "sources": sources}
