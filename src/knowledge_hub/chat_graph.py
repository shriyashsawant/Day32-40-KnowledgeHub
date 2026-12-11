"""LangGraph chat flow with deterministic routing and typed JSON/RAG tools."""

from difflib import SequenceMatcher
import json
import re
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

from knowledge_hub.claims_data import get_claim, load_json
from knowledge_hub.claims_service import get_claim_details, lookup_policy_coverage, search_claim_documents
from knowledge_hub.assessment import calculate_estimate
from knowledge_hub.settings import CHAT_MODEL


class ChatState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    route: str
    role: str


class SearchInput(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class ClaimInput(BaseModel):
    claim_id: str = Field(min_length=1, max_length=32)


class ClaimSearchInput(BaseModel):
    query: str = Field(min_length=1, max_length=200)


class EstimateInput(BaseModel):
    question: str = Field(min_length=1, max_length=500, description="Damage description and optional claim ID")


class PolicyInput(BaseModel):
    claim_id: str = Field(min_length=1, max_length=32)


def _last_user_text(state: ChatState) -> str:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""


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


def _claim_tool(claim_id: str) -> dict:
    return get_claim_details(claim_id)


def _claim_search_tool(query: str) -> dict:
    """Find synthetic claims by ID or damage description."""
    claims = load_json("structured_data/claims.json")
    claim_id = next(
        (claim["claim_id"] for claim in claims if claim["claim_id"].casefold() in query.casefold()),
        None,
    )
    if claim_id:
        matches = [claim for claim in claims if claim["claim_id"] == claim_id]
    else:
        query_words = set(re.findall(r"[a-z0-9]+", query.casefold()))
        matches = []
        for claim in claims:
            damage_words = set(re.findall(r"[a-z0-9]+", claim["damage_type"].replace("_", " ")))
            if damage_words.issubset(query_words):
                matches.append(claim)
    return {
        "ok": bool(matches),
        "claims": [
            {
                "claim_id": claim["claim_id"],
                "policy_number": claim["policy_number"],
                "damage_type": claim["damage_type"],
                "reported_description": claim["reported_description"],
                "claim_status": claim["claim_status"],
            }
            for claim in matches
        ],
        "message": None if matches else "No synthetic claim matched that ID or damage description.",
    }


def _coverage_tool(claim_id: str) -> dict:
    claim = get_claim(claim_id)
    if claim is None:
        return {"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": f"No claim found for {claim_id}"}
    coverage = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
    return {"claim_id": claim_id, "claim": claim, "coverage": coverage}


def _estimate_tool(question: str) -> dict:
    claims = load_json("structured_data/claims.json")
    rate_card = load_json("structured_data/rate_card.json")
    normalized = "".join(char for char in question.casefold() if char.isalnum())
    claim_id = next((c["claim_id"] for c in claims if c["claim_id"].casefold() in question.casefold()), None)
    candidates = [c for c in claims if c["claim_id"] == claim_id] if claim_id else []
    if not candidates:
        words = [word for word in question.casefold().replace("_", " ").split() if word.isalnum()]
        for claim in claims:
            damage = claim["damage_type"]
            damage_flat = damage.replace("_", "")
            if damage_flat in normalized or any(
                SequenceMatcher(None, damage_flat, "".join(words[start:start + width])).ratio() >= 0.80
                for width in range(1, len(damage.split("_")) + 1)
                for start in range(max(0, len(words) - width + 1))
            ):
                candidates.append(claim)
    if not candidates:
        return {
            "ok": False,
            "message": "I could not identify a damage type. Please provide the damage type or a synthetic claim ID.",
            "available_damage_types": sorted(rate_card["damage_types"]),
        }
    estimates = []
    for claim in candidates:
        estimate = calculate_estimate(claim["damage_type"], claim["vehicle_type"], claim.get("severity", "moderate"))
        estimates.append({
            "claim_id": claim["claim_id"],
            "damage_type": claim["damage_type"],
            "vehicle_type": claim["vehicle_type"],
            "severity": claim["severity"],
            "estimate": estimate,
        })
    return {
        "ok": True,
        "estimates": estimates,
        "contractor": "No assigned repair contractor is recorded in the synthetic claims data.",
        "notice": "Indicative training-only estimates; not a final quotation or repair authorization.",
    }


def _build_tools(role: str) -> dict[str, StructuredTool]:
    if not _role_allowed(role):
        raise PermissionError("This role is not authorized to access the synthetic claims assistant.")
    return {
        "knowledge_search": StructuredTool.from_function(
            func=lambda question: _document_search(question, role),
            name="knowledge_search",
            description="Search indexed policy and SOP PDFs; cite document_id and page/section. Use for policy wording and procedures.",
            args_schema=SearchInput,
        ),
        "claim_details": StructuredTool.from_function(
            func=_claim_tool,
            name="claim_details",
            description="Look up an exact synthetic claim ID in the structured claims JSON.",
            args_schema=ClaimInput,
        ),
        "claim_search": StructuredTool.from_function(
            func=_claim_search_tool,
            name="claim_search",
            description="Find synthetic claims by claim ID or damage description and return their linked policy numbers. Use when the user asks which claim or policy is associated with a damage type.",
            args_schema=ClaimSearchInput,
        ),
        "claim_coverage": StructuredTool.from_function(
            func=_coverage_tool,
            name="claim_coverage",
            description="Read a claim and policy/rule JSON and return the deterministic coverage result. Requires claim ID.",
            args_schema=PolicyInput,
        ),
        "repair_estimate": StructuredTool.from_function(
            func=_estimate_tool,
            name="repair_estimate",
            description="Calculate indicative repair estimates from structured claims and rate-card JSON; report whether contractor is recorded.",
            args_schema=EstimateInput,
        ),
    }


def route_question(state: ChatState) -> dict:
    """Select the task path before the model sees any tools."""
    question = _last_user_text(state)
    normalized = question.casefold()
    if not question.strip():
        route = "empty"
    elif normalized.strip() in {"hi", "hello", "hey", "hello!", "hi!"}:
        route = "greeting"
    elif any(term in normalized for term in (
        "policy number", "policy no", "policy id", "which policy",
        "claim number", "claim id", "which claim", "claim reference",
    )):
        route = "claim"
    elif any(term in normalized for term in ("cost", "price", "estimate", "repair", "bumper", "damaged", "damage")):
        route = "repair_estimate"
    elif any(term in normalized for term in ("coverage", "covered", "claim status", "claim details")) or "clm-" in normalized:
        route = "claim"
    else:
        route = "knowledge"
    return {"route": route}


def _route_after_classification(state: ChatState) -> str:
    return "respond_directly" if state.get("route") in {"empty", "greeting"} else "agent"


def _direct_response(state: ChatState) -> dict:
    question = _last_user_text(state)
    answer = "Hello! How can I help with a synthetic policy, claim procedure, or coverage question?" if state.get("route") == "greeting" else "Please enter a question."
    return {"messages": [AIMessage(content=answer)]}


def _agent(state: ChatState) -> dict:
    from langchain_google_genai import ChatGoogleGenerativeAI

    role = state.get("role", "claims_officer")
    if not _role_allowed(role):
        return {"messages": [AIMessage(content="This role is not authorized for this claims knowledge assistant.")]}
    tool_map = _build_tools(role)
    route = state.get("route", "knowledge")
    allowed = {
        "knowledge": ["knowledge_search"],
        "claim": ["claim_details", "claim_search", "claim_coverage", "knowledge_search"],
        "repair_estimate": ["repair_estimate"],
    }.get(route, ["knowledge_search"])
    tools = [tool_map[name] for name in allowed]
    model = ChatGoogleGenerativeAI(model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2).bind_tools(tools)
    instructions = (
        "You are KnowledgeHub, a synthetic insurance training assistant. All data is fictional. "
        "Use only the available tools and their results for factual answers; do not invent claim details, costs, "
        "contractors, policies, or citations. You MUST call an appropriate tool for this request. "
        "Cite document evidence as [document_id, page/section]. State when the JSON data does not record a value. "
        f"Selected task route: {route}. Use only the tools made available for this route."
    )
    response = model.invoke([SystemMessage(content=instructions), *state.get("messages", [])])
    return {"messages": [response]}


def _after_agent(state: ChatState) -> str:
    last = state.get("messages", [])[-1] if state.get("messages") else None
    return "execute_tools" if isinstance(last, AIMessage) and last.tool_calls else "end"


def _execute_tools(state: ChatState) -> dict:
    from langchain_core.messages import ToolMessage

    role = state.get("role", "claims_officer")
    tools = _build_tools(role)
    allowed_by_route = {
        "knowledge": {"knowledge_search"},
        "claim": {"claim_details", "claim_search", "claim_coverage", "knowledge_search"},
        "repair_estimate": {"repair_estimate"},
    }.get(state.get("route", ""), set())
    last = state["messages"][-1]
    results = []
    for call in last.tool_calls:
        name = call.get("name", "")
        if name not in allowed_by_route or name not in tools:
            result = {"error": "Tool is not allowed for this route."}
        else:
            try:
                result = tools[name].invoke(call.get("args", {}))
            except Exception as error:
                result = {"error": str(error)}
        results.append(ToolMessage(content=json.dumps(result, default=str), name=name, tool_call_id=call["id"]))
    return {"messages": results}


def _build_chat_graph():
    graph = StateGraph(ChatState)
    graph.add_node("route", route_question)
    graph.add_node("direct_response", _direct_response)
    graph.add_node("agent", _agent)
    graph.add_node("execute_tools", _execute_tools)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", _route_after_classification, {
        "respond_directly": "direct_response",
        "agent": "agent",
    })
    graph.add_edge("direct_response", END)
    graph.add_conditional_edges("agent", _after_agent, {"execute_tools": "execute_tools", "end": END})
    graph.add_edge("execute_tools", "agent")
    return graph.compile()


CHAT_GRAPH = _build_chat_graph()


def answer_chat(question: str, role: str = "claims_officer") -> dict:
    """Run one API chat turn and return answer, route, and cited sources."""
    if not question.strip():
        raise ValueError("question cannot be empty")
    result = CHAT_GRAPH.invoke(
        {"messages": [HumanMessage(content=question)], "role": role},
        config={"recursion_limit": 12},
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
        if message.name == "knowledge_search":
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
        elif message.name == "claim_details" and tool_result.get("ok"):
            sources.append({"source": "claims.json", "page": tool_result["claim"]["claim_id"]})
        elif message.name == "claim_search":
            for claim in tool_result.get("claims", []):
                sources.extend([
                    {"source": "claims.json", "page": claim["claim_id"]},
                    {"source": "policies.json", "page": claim["policy_number"]},
                ])
        elif message.name == "claim_coverage":
            claim = tool_result.get("claim", {})
            coverage = tool_result.get("coverage", {})
            if claim:
                sources.extend([
                    {"source": "claims.json", "page": claim.get("claim_id", "unknown")},
                    {"source": "policies.json", "page": claim.get("policy_number", "unknown")},
                ])
            for rule_id in coverage.get("rule_ids", []):
                sources.append({"source": "coverage_rules.json", "page": rule_id})
        elif message.name == "repair_estimate":
            estimates = tool_result.get("estimates", [])
            sources.extend({"source": "claims.json", "page": item["claim_id"]} for item in estimates)
            if estimates:
                sources.append({
                    "source": "rate_card.json",
                    "page": estimates[0]["estimate"].get("rate_card_id", "rate card"),
                })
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
    return {"answer": answer, "route": result.get("route"), "sources": sources}
