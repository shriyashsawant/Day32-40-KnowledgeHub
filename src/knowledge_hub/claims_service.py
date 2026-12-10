"""Deterministic access to the fictional claims-pack JSON data."""

from datetime import date
from typing import Any

from knowledge_hub.claims_data import get_claim, get_policy, load_json


def get_claim_details(claim_id: str) -> dict[str, Any]:
    """Return one synthetic claim without model-generated changes."""
    if not claim_id.strip():
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "claim_id is required"}
    claim = get_claim(claim_id.strip())
    if claim is None:
        return {"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": f"No claim found for {claim_id}"}
    return {"ok": True, "claim": claim}


def lookup_policy_coverage(policy_number: str, incident_date: str, damage_type: str) -> dict[str, Any]:
    """Apply deterministic policy-period and coverage rules from JSON fixtures."""
    if not policy_number.strip() or not damage_type.strip():
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "policy_number and damage_type are required"}
    try:
        incident = date.fromisoformat(incident_date)
    except (TypeError, ValueError):
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "incident_date must use YYYY-MM-DD"}
    policy = get_policy(policy_number)
    if policy is None:
        return {"ok": False, "error_code": "POLICY_NOT_FOUND", "message": f"No policy found for {policy_number}"}

    rules = {item["rule_id"]: item for item in load_json("structured_data/coverage_rules.json")["rules"]}
    rule_id, result = "UNMATCHED-001", "needs_review"
    if incident < date.fromisoformat(policy["effective_date"]) or incident > date.fromisoformat(policy["expiry_date"]):
        rule_id, result = "PERIOD-001", "not_covered"
    elif policy.get("cancelled_effective_date") and incident >= date.fromisoformat(policy["cancelled_effective_date"]):
        rule_id, result = "CANCEL-001", "not_covered"
    elif policy["policy_type"] == "third_party_only":
        rule_id, result = "TP-OWN-001", "not_covered"
    elif damage_type.casefold() in {"wear_and_tear", "mechanical_breakdown"}:
        rule_id, result = "WEAR-001", "not_covered"
    elif policy["policy_type"] == "comprehensive":
        rule_id, result = "OD-ACC-001", "needs_review"
    rule = rules.get(rule_id, {"reason": "No sample rule matched; human review is required."})
    return {
        "ok": True,
        "policy_active_on_incident_date": result != "not_covered" or rule_id not in {"PERIOD-001", "CANCEL-001"},
        "coverage_result": result,
        "applicable_clauses": [policy["document_id"]],
        "exclusions_checked": ["WEAR-001"],
        "rule_ids": [rule_id],
        "reason": rule["reason"],
        "policy_period": {"effective_date": policy["effective_date"], "expiry_date": policy["expiry_date"]},
    }


def search_claim_documents(
    query: str,
    role: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Search indexed policy/SOP PDFs, restricting historical claims before ranking."""
    from knowledge_hub.retrieval import hybrid_search
    from knowledge_hub.vector_store import open_vector_store

    if role not in {"claims_officer", "claims_reviewer", "reviewer", "auditor"}:
        raise PermissionError("role is not authorized for the synthetic corpus")
    if not query.strip() or not 1 <= top_k <= 10:
        raise ValueError("query must be non-empty and top_k must be between 1 and 10")
    role_types = ["policy", "sop", "historical_claim"] if role in {"claims_reviewer", "reviewer", "auditor"} else ["policy", "sop"]
    if source_types is not None and not set(source_types).issubset({"policy", "sop", "historical_claim"}):
        raise ValueError("source_types contains an unsupported value")
    permitted_types = [kind for kind in role_types if source_types is None or kind in source_types]
    if not permitted_types:
        return []
    store = open_vector_store(collection_name="knowledgehub_claims")
    records = store.get(include=["metadatas"])
    if not records.get("ids"):
        raise RuntimeError("Claims document index is empty; run scripts.ingest_claims_pack")
    docs = hybrid_search(
        query,
        limit=top_k,
        candidate_limit=max(20, top_k),
        store=store,
        metadata_filter={"source_type": {"$in": permitted_types}},
    )
    results = []
    seen_pages = set()
    for doc in docs:
        if doc.metadata.get("source_type") not in permitted_types:
            continue
        document_id = doc.metadata.get("document_id", doc.metadata.get("source_id", "unknown"))
        section = doc.metadata.get("section", doc.metadata.get("page_number", "unknown"))
        citation_key = (document_id, str(section))
        if citation_key in seen_pages:
            continue
        seen_pages.add(citation_key)
        results.append({
            "text": doc.page_content[:900],
            "document_id": document_id,
            "source_type": doc.metadata.get("source_type", "unknown"),
            "section": section,
        })
    return results


def search_synthetic_pack(query: str, source_types: list[str] | None = None, top_k: int = 5, role: str = "claims_officer") -> list[dict[str, Any]]:
    """Offline lexical fallback for release demos when no Chroma index is built."""
    import re
    from pathlib import Path
    from pypdf import PdfReader

    if role not in {"claims_officer", "claims_reviewer", "reviewer", "auditor"}:
        raise PermissionError("role is not authorized for the synthetic corpus")
    if not query.strip() or not 1 <= top_k <= 10:
        raise ValueError("query must be non-empty and top_k must be between 1 and 10")
    root = Path(__file__).resolve().parents[2] / "data" / "KnowledgeHub_Synthetic_Data_Pack"
    manifest = load_json("metadata/document_metadata.json")
    query_terms = set(re.findall(r"[a-z0-9]+", query.casefold()))
    results = []
    for record in manifest:
        kind = record["source_type"]
        if source_types and kind not in source_types:
            continue
        if kind == "historical_claim" and role not in {"claims_reviewer", "reviewer", "auditor"}:
            continue
        for page_number, page in enumerate(PdfReader(str(root / record["file_pdf"])).pages, start=1):
            text = page.extract_text() or ""
            score = len(query_terms.intersection(re.findall(r"[a-z0-9]+", text.casefold())))
            if score:
                results.append({
                    "text": text[:900],
                    "document_id": record["document_id"],
                    "title": record["title"],
                    "source_type": kind,
                    "section": page_number,
                    "access_level": record["access_level"],
                    "match_count": score,
                })
    results.sort(key=lambda item: (-item["match_count"], item["document_id"], item["section"]))
    return results[:top_k]
