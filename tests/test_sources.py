import json

from langchain_core.messages import ToolMessage

from knowledge_hub.source_citations import collect_sources
from knowledge_hub.config.settings import SQLITE_DB_PATH
from knowledge_hub.source_citations import source_label


def test_repeated_calls_keep_pages_and_records_in_order():
    messages = []

    def add(name, result):
        messages.append(ToolMessage(name=name, content=json.dumps(result), tool_call_id=str(len(messages))))

    for page in [1, 2, 1]:
        add("search_policy_documents", {"results": [{"document_id": "POL-001", "section": page}]})
    for number in ["CLM-1001", "CLM-1002"]:
        add("lookup_claims", {"claims": [{"claim_id": number}]})
    claim = {"claim_id": "CLM-1011", "policy_number": "POLICY-5001", "record_source": "registered_claims"}
    add("check_claim_coverage", {"claim": claim, "coverage": {"rule_ids": ["OD-ACC-001"]}})
    add("estimate_repair_cost", {"claim": claim, "estimate": {"rate_card_id": "RC-2026-01"}})
    assert list(map(source_label, collect_sources(messages))) == [
        "POL-001, page 1", "POL-001, page 2", f"{SQLITE_DB_PATH.name}, CLM-1001", f"{SQLITE_DB_PATH.name}, CLM-1002",
        f"{SQLITE_DB_PATH.name}, CLM-1011", f"{SQLITE_DB_PATH.name}, POLICY-5001",
        "coverage_rules.json, OD-ACC-001", "rate_card.json, RC-2026-01",
    ]
