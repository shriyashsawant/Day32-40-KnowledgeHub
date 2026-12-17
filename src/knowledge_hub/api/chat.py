"""Single tool-calling chat agent for RAG and structured claim lookups."""

import json
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from knowledge_hub.api.direct import direct_answer, claim_reference
from knowledge_hub.claims.assessment import calculate_estimate
from knowledge_hub.claims.claims_service import lookup_policy_coverage, search_claim_documents
from knowledge_hub.config.settings import CHAT_MODEL
from knowledge_hub.data.claims_data import get_all_claims, get_claim, get_policy, load_json


class ChatState(TypedDict):
    messages: Annotated[list, add_messages]


def _normalize(value: str) -> str:
    """Match natural labels like 'fire damage' to JSON's 'fire_damage'."""
    return value.strip().casefold().replace("-", "_").replace(" ", "_")


def _content_as_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(item.get("text", "")) if isinstance(item, dict) else str(item)
            for item in content
            if not isinstance(item, dict) or "text" in item
        )
    return str(content)


def _claim_lookup(
    claim_id: str | None = None,
    damage_type: str | None = None,
    customer_id: str | None = None,
    list_all: bool = False,
) -> dict:
    """Look up claims, scoped to the selected demo customer when applicable."""
    if not claim_id and not damage_type and not list_all:
        return {"ok": False, "claims": [], "message": "Provide a claim ID or damage type."}
    if customer_id:
        from knowledge_hub.data.claim_intake import list_registered_claims

        claims = list_registered_claims(customer_id)
    else:
        claims = get_all_claims()
    normalized_damage = _normalize(damage_type) if damage_type else None
    matches = [
        claim for claim in claims
        if (not claim_id or claim["claim_id"].casefold() == claim_id.strip().casefold())
        and (not normalized_damage or claim["damage_type"].casefold() == normalized_damage)
    ]
    message = None
    if list_all and customer_id and not matches:
        message = "No registered claims are linked to the selected demo customer."
    result = {"ok": bool(matches), "claims": matches}
    if message:
        result["message"] = message
    return result


def _policy_lookup(policy_number: str, customer_id: str | None = None) -> dict:
    """Look up a policy record, checking demo-customer ownership."""
    if customer_id:
        from knowledge_hub.data.claim_intake import registered_policy_numbers

        if policy_number.strip().upper() not in registered_policy_numbers(customer_id):
            return {"ok": False, "message": "No registered policy is linked to this demo user."}
    policy = get_policy(policy_number.strip().upper())
    return {"ok": policy is not None, "policy": policy}


def _coverage_check(claim_id: str, customer_id: str | None = None) -> dict:
    """Run deterministic coverage rules for one identified claim."""
    if customer_id:
        from knowledge_hub.data.claim_intake import get_registered_claim

        claim = get_registered_claim(claim_id.strip(), customer_id)
    else:
        claim = get_claim(claim_id.strip())
    if claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}."}
    coverage = lookup_policy_coverage(
        claim["policy_number"], claim["incident_date"], claim["damage_type"]
    )
    return {"ok": True, "claim": claim, "coverage": coverage}


def _rate_card_estimate(
    damage_type: str | None = None,
    vehicle_type: str | None = None,
    severity: str | None = None,
    claim_id: str | None = None,
) -> dict:
    """Calculate an indicative rate-card estimate; severity defaults to moderate."""
    claim = get_claim(claim_id) if claim_id else None
    if claim_id and claim is None:
        return {"ok": False, "message": f"No claim found for {claim_id}."}
    damage_type = damage_type or (claim or {}).get("damage_type")
    vehicle_type = vehicle_type or (claim or {}).get("vehicle_type")
    severity = severity or (claim or {}).get("severity") or "moderate"
    if not damage_type:
        return {"ok": False, "message": "Describe the damaged part to estimate repair cost."}
    if not vehicle_type:
        return {
            "ok": False,
            "message": "Vehicle type is required for the estimate. Choose hatchback, sedan, or SUV.",
        }

    rate_card = load_json("structured_data/rate_card.json")
    vehicle_type = next(
        (item for item in rate_card["labour_rate_per_hour"]
         if item.casefold() == vehicle_type.strip().casefold()),
        vehicle_type,
    )
    severity = next(
        (item for item in rate_card["severity_multiplier"]
         if item.casefold() == severity.strip().casefold()),
        severity,
    )
    estimate = calculate_estimate(_normalize(damage_type), vehicle_type, severity)
    return {"ok": estimate.get("ok", False), "claim": claim, "estimate": estimate}


def _build_tools(role: str, customer_id: str | None) -> list[StructuredTool]:
    """Bind role/customer context to a small set of tools."""
    def search_policy_documents(query: str) -> str:
        """Search policy and procedure documents and return cited passages."""
        try:
            records = search_claim_documents(query, role, top_k=5)
            return json.dumps({"ok": True, "results": records})
        except Exception as error:
            return json.dumps({"ok": False, "message": str(error), "results": []})

    def lookup_claims(
        claim_id: str | None = None,
        damage_type: str | None = None,
        list_all: bool = False,
    ) -> str:
        """Look up claims by ID or damage type; list_all returns role-visible claims."""
        result = _claim_lookup(
            claim_id, damage_type, customer_id if role == "customer" else None, list_all
        )
        return json.dumps(result, default=str)

    def lookup_policy(policy_number: str) -> str:
        """Look up one policy by its policy number."""
        result = _policy_lookup(
            policy_number, customer_id if role == "customer" else None
        )
        return json.dumps(result, default=str)

    def check_claim_coverage(claim_id: str) -> str:
        """Check the policy-period and coverage rules for an identified claim."""
        result = _coverage_check(
            claim_id, customer_id if role == "customer" else None
        )
        return json.dumps(result, default=str)

    def estimate_repair_cost(
        damage_type: str | None = None,
        vehicle_type: str | None = None,
        claim_id: str | None = None,
    ) -> str:
        """Estimate repair cost from the rate card; defaults severity to moderate."""
        if role == "customer" and claim_id:
            from knowledge_hub.data.claim_intake import get_registered_claim

            owned_claim = get_registered_claim(claim_id, customer_id or "")
            if not owned_claim:
                return json.dumps({
                    "ok": False,
                    "message": "No registered claim linked to this demo user.",
                })
            return json.dumps(_rate_card_estimate(
                damage_type or owned_claim["damage_type"],
                vehicle_type or owned_claim["vehicle_type"],
                owned_claim.get("severity") or "moderate",
                claim_id,
            ), default=str)
        return json.dumps(
            _rate_card_estimate(damage_type, vehicle_type, claim_id=claim_id),
            default=str,
        )

    return [
        StructuredTool.from_function(
            search_policy_documents,
            name="search_policy_documents",
            description=(
                "RAG search for general policy coverage, policy wording, or what-to-do/SOP guidance. "
                "Use this for general questions without requiring a claim ID."
            ),
        ),
        StructuredTool.from_function(
            lookup_claims,
            name="lookup_claims",
            description=(
                "Look up claim facts by claim ID or damage type. Use list_all=true for all visible claims; "
                "customer role only sees claims registered to its selected demo customer."
            ),
        ),
        StructuredTool.from_function(
            lookup_policy,
            name="lookup_policy",
            description="Look up a specific policy when the user supplies its policy number.",
        ),
        StructuredTool.from_function(
            check_claim_coverage,
            name="check_claim_coverage",
            description=(
                "Run deterministic policy-period and coverage checks for a specific claim ID. "
                "Do not use this for general policy wording questions."
            ),
        ),
        StructuredTool.from_function(
            estimate_repair_cost,
            name="estimate_repair_cost",
            description=(
                "Calculate an indicative repair estimate. Needs damage type and vehicle type, or a claim ID. "
                "Severity defaults to moderate; do not ask the user for severity."
            ),
        ),
    ]


def _build_chat_graph(role: str, customer_id: str | None, summary: str):
    """Build one small bind-tools agent loop with add_messages state reduction."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    tools = _build_tools(role, customer_id)
    model = ChatGoogleGenerativeAI(
        model=CHAT_MODEL, temperature=0, timeout=15, max_retries=2
    ).bind_tools(tools)
    system_prompt = (
        "You are KnowledgeHub, a concise assistant for fictional claims training data. "
        "Use tools for claims, policies, coverage, estimates, and policy/SOP questions; do not invent records. "
        "For general coverage or next-step questions, search policy documents rather than asking for a claim ID. "
        "For claim-specific coverage, use the identified claim. For estimates, ask only for vehicle type if missing; "
        "assume moderate severity and never ask the user for severity. Explain that coverage/estimates are indicative. "
        "A customer may only see their registered claims and policies. The role is a demo persona, not verified identity. "
        f"Current role: {role}; selected demo customer ID: {customer_id or 'not provided'}."
    )
    if summary:
        system_prompt += f"\n\nConversation summary:\n{summary}"

    def call_agent(state: ChatState) -> dict:
        response = model.invoke([
            SystemMessage(content=system_prompt),
            *state["messages"],
        ])
        return {"messages": [response]}

    def route_after_agent(state: ChatState) -> str:
        latest = state["messages"][-1]
        return "tools" if getattr(latest, "tool_calls", None) else "end"

    graph = StateGraph(ChatState)
    graph.add_node("agent", call_agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent", route_after_agent, {"tools": "tools", "end": END}
    )
    graph.add_edge("tools", "agent")
    return graph.compile()


def _sources_from_results(results: dict) -> list[dict[str, str]]:
    """Create citations only from tool results returned to the agent."""
    sources: list[dict[str, str]] = []

    def add(source: str, page: object) -> None:
        item = {"source": source, "page": str(page)}
        if item not in sources:
            sources.append(item)

    for document in results.get("search_policy_documents", {}).get("results", []):
        add(document.get("document_id", "unknown"), document.get("section", "unknown"))
    for claim in results.get("lookup_claims", {}).get("claims", []):
        add(*claim_reference(claim))
    for result in results.get("lookup_policy", []):
        policy = result.get("policy") or {}
        if policy.get("policy_number"):
            add("policies.json", policy["policy_number"])
    for result in results.get("check_claim_coverage", []):
        claim = result.get("claim") or {}
        if claim:
            add(*claim_reference(claim))
            add("policies.json", claim.get("policy_number", "unknown"))
        for rule_id in result.get("coverage", {}).get("rule_ids", []):
            add("coverage_rules.json", rule_id)
    for result in results.get("estimate_repair_cost", []):
        estimate = result.get("estimate") or {}
        if estimate.get("rate_card_id"):
            add("rate_card.json", estimate["rate_card_id"])
    return sources


def answer_chat(
    question: str,
    role: str = "claims_officer",
    customer_id: str | None = None,
    history: list[dict] | None = None,
    summary: str = "",
) -> dict:
    """Run a single tool-calling agent turn with persisted chat context."""
    if not question.strip():
        raise ValueError("question cannot be empty")

    local = direct_answer(question, role, customer_id)
    if local is not None:
        return local

    messages = []
    for item in history or []:
        if item["role"] == "user":
            messages.append(HumanMessage(content=item["content"]))
        elif item["role"] == "assistant":
            messages.append(AIMessage(content=item["content"]))
    messages.append(HumanMessage(content=question))

    graph = _build_chat_graph(role, customer_id, summary)
    result = graph.invoke(
        {"messages": messages},
        config={"recursion_limit": 16},
    )
    tool_results: dict = {}
    for message in result.get("messages", []):
        if isinstance(message, ToolMessage):
            try:
                payload = json.loads(message.content)
            except (TypeError, json.JSONDecodeError):
                payload = {"message": str(message.content)}
            if message.name in {"lookup_policy", "check_claim_coverage", "estimate_repair_cost"}:
                tool_results.setdefault(message.name, []).append(payload)
            else:
                tool_results[message.name] = payload

    messages = result.get("messages", [])
    answer_message = next(
        (message for message in reversed(messages) if isinstance(message, AIMessage)),
        None,
    )
    answer = (
        _content_as_text(answer_message.content)
        if answer_message else "I could not generate an answer."
    )
    sources = _sources_from_results(tool_results)
    missing = [source for source in sources if f"[{source['source']}" not in answer]
    if missing:
        citations = ", ".join(
            f"[{source['source']}, {source['page']}]"
            if source["source"].endswith(".json")
            else f"[{source['source']}, page {source['page']}]"
            for source in missing
        )
        answer = f"{answer.rstrip()}\n\nSources: {citations}"
    return {"answer": answer, "route": "tool_agent", "sources": sources}
