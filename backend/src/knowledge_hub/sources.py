import json

from knowledge_hub.config.settings import SQLITE_DB_PATH


def claim_reference(claim):
    """Identify a claim by its database file and claim ID."""
    return SQLITE_DB_PATH.name, claim["claim_id"]


def source_label(reference):
    """Format a PDF page or database record as a citation."""
    name = reference["source"]
    key = reference["page"]
    if name.startswith(("POL-", "SOP-", "HIST-")):
        return f"{name}, page {key}"
    return f"{name}, {key}"


def tool_references(name, result):
    """Yield every record consulted by one tool call, including estimate inputs."""
    for page in result.get("results", []):
        yield page["document_id"], page["section"]
    if name == "lookup_claims":
        for claim in result.get("claims", []):
            yield claim_reference(claim)
    elif name == "lookup_policy" and result.get("policy"):
        yield SQLITE_DB_PATH.name, result["policy"]["policy_number"]
    elif name == "check_claim_coverage" and result.get("claim"):
        claim = result["claim"]
        yield claim_reference(claim)
        yield SQLITE_DB_PATH.name, claim["policy_number"]
        for rule in result["coverage"].get("rule_ids", []):
            if rule == "UNMATCHED-001":
                continue
            yield "coverage_rules.json", rule
    elif name == "estimate_repair_cost":
        if result.get("claim"):
            yield claim_reference(result["claim"])
        card = result.get("estimate", {}).get("rate_card_id")
        if card:
            yield "rate_card.json", card


def collect_sources(messages):
    """Keep first-seen order and deduplicate exact record/page pairs across calls."""
    from langchain_core.messages import ToolMessage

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
