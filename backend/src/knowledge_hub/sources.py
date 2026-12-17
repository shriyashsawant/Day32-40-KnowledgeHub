"""Identify a source by both the document and its page or record key."""

import json

from langchain_core.messages import ToolMessage

from knowledge_hub.config.settings import SQLITE_DB_PATH


def claim_reference(claim):
    registered = claim.get("record_source") == "registered_claims"
    return (SQLITE_DB_PATH.name if registered else "claims.json", claim["claim_id"])


def source_label(reference):
    name = reference["source"]
    key = reference["page"]
    if name.startswith(("POL-", "SOP-", "HIST-")):
        return f"{name}, page {key}"
    return f"{name}, {key}"


def tool_references(name, result):
    """Yield every record consulted by one tool call, including estimate inputs."""
    if name == "search_policy_documents":
        for page in result.get("results", []):
            yield page["document_id"], page["section"]
    elif name == "lookup_claims":
        for claim in result.get("claims", []):
            yield claim_reference(claim)
    elif name == "lookup_policy" and result.get("policy"):
        yield "policies.json", result["policy"]["policy_number"]
    elif name == "check_claim_coverage" and result.get("claim"):
        claim = result["claim"]
        yield claim_reference(claim)
        yield "policies.json", claim["policy_number"]
        for rule in result["coverage"].get("rule_ids", []):
            yield "coverage_rules.json", rule
    elif name == "estimate_repair_cost":
        if result.get("claim"):
            yield claim_reference(result["claim"])
        card = result.get("estimate", {}).get("rate_card_id")
        if card:
            yield "rate_card.json", card


def collect_sources(messages):
    """Keep first-seen order and deduplicate exact record/page pairs across calls."""
    seen = {}
    for message in messages:
        if not isinstance(message, ToolMessage):
            continue
        try:
            payload = json.loads(message.content)
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            for name, key in tool_references(message.name, payload):
                seen[name, str(key)] = None
    return [{"source": name, "page": key} for name, key in seen]
