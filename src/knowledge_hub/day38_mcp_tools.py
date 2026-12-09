"""Small MCP-facing wrappers around the existing local KnowledgeHub services."""

# Import date parsing so policy decisions are deterministic and testable.
from datetime import date
# Import JSON-like types for readable result annotations.
from typing import Any
# Import regular expressions for the very small local evidence fallback.
import re
# Reuse the existing local claim and policy readers.
from knowledge_hub.claims_data import get_claim, get_policy, load_json


# Return a stable response envelope for a synthetic claim lookup.
def get_claim_details(claim_id: str) -> dict[str, Any]:
    # Reject empty identifiers before looking in the local data pack.
    if not claim_id.strip():
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "claim_id is required"}
    # Read the requested fictional claim from the shared dataset function.
    claim = get_claim(claim_id)
    # Return the same stable not-found shape for missing records.
    if claim is None:
        return {"ok": False, "error_code": "CLAIM_NOT_FOUND", "message": f"No claim found for {claim_id}"}
    # Return the original structured row without rewriting authoritative facts.
    return {"ok": True, "claim": claim}


# Apply the sample policy rules for the supplied policy, date, and damage.
def lookup_policy_coverage(policy_number: str, incident_date: str, damage_type: str) -> dict[str, Any]:
    # Check the plain input fields before parsing or reading data.
    if not policy_number.strip() or not damage_type.strip():
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "policy_number and damage_type are required"}
    # Parse the ISO date and report malformed values as a stable tool error.
    try:
        incident = date.fromisoformat(incident_date)
    except (TypeError, ValueError):
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "incident_date must use YYYY-MM-DD"}
    # Load the requested synthetic policy through the shared data helper.
    policy = get_policy(policy_number)
    # Stop safely when the fixture has no matching policy.
    if policy is None:
        return {"ok": False, "error_code": "POLICY_NOT_FOUND", "message": f"No policy found for {policy_number}"}
    # Load only the deterministic rule definitions shipped in the fictional pack.
    rule_set = load_json("structured_data/coverage_rules.json")
    # Build a quick lookup so each result includes its rule explanation.
    rules = {item["rule_id"]: item for item in rule_set["rules"]}
    # Begin with the conservative result for an unmatched damage category.
    rule_id = "UNMATCHED-001"
    result = "needs_review"
    reason = "No sample rule matched; human review is required."
    # Check the coverage period before applying a damage-specific rule.
    if incident < date.fromisoformat(policy["effective_date"]) or incident > date.fromisoformat(policy["expiry_date"]):
        rule_id, result = "PERIOD-001", "not_covered"
    # Check an effective cancellation date before considering policy type.
    elif policy.get("cancelled_effective_date") and incident >= date.fromisoformat(policy["cancelled_effective_date"]):
        rule_id, result = "CANCEL-001", "not_covered"
    # Apply the sample rule for own-vehicle damage under third-party-only cover.
    elif policy["policy_type"] == "third_party_only":
        rule_id, result = "TP-OWN-001", "not_covered"
    # Identify explicit excluded damage categories from the fixture rules.
    elif damage_type.casefold() in {"wear_and_tear", "mechanical_breakdown"}:
        rule_id, result = "WEAR-001", "not_covered"
    # Active comprehensive cover still needs evidence and human review.
    elif policy["policy_type"] == "comprehensive":
        rule_id, result = "OD-ACC-001", "needs_review"
    # Return all rule references and policy dates with the decision.
    selected_rule = rules.get(rule_id, {"reason": reason})
    return {"ok": True, "policy_active_on_incident_date": result != "not_covered" or rule_id not in {"PERIOD-001", "CANCEL-001"}, "coverage_result": result, "applicable_clauses": [policy["document_id"]], "exclusions_checked": ["WEAR-001"], "rule_ids": [rule_id], "reason": selected_rule["reason"], "policy_period": {"effective_date": policy["effective_date"], "expiry_date": policy["expiry_date"]}}


# Search the included PDF corpus locally and retain page citation metadata.
def search_synthetic_pack(query: str, source_types: list[str] | None = None, top_k: int = 5, role: str = "claims_officer") -> list[dict[str, Any]]:
    # Require an authorized role before reading any restricted text.
    if role not in {"claims_officer", "claims_reviewer"}:
        raise PermissionError("role is not authorized for the synthetic corpus")
    # Read the corpus inventory so document IDs and access levels stay consistent.
    from pathlib import Path
    # Resolve the project root from this reusable module file.
    project_root = Path(__file__).resolve().parents[2]
    # Load source type, title and access metadata from the dataset manifest.
    manifest = load_json("metadata/document_metadata.json")
    # Import PDF text extraction without loading TXT mirrors as duplicates.
    from pypdf import PdfReader
    # Normalize query words for the small deterministic fallback ranker.
    query_terms = set(re.findall(r"[a-z0-9]+", query.casefold()))
    # Collect only matching pages with page-level citations.
    results = []
    for record in manifest:
        # Enforce any requested source-type filter before opening a file.
        if source_types and record["source_type"] not in source_types:
            continue
        # Hide historical examples from claims officers.
        if record["source_type"] == "historical_claim" and role != "claims_reviewer":
            continue
        # Resolve the PDF in the local cleaned pack, never its text mirror.
        pdf_path = project_root / "data" / "KnowledgeHub_Synthetic_Data_Pack" / record["file_pdf"]
        # Read each page and score direct word overlap for deterministic ranking.
        for page_number, page in enumerate(PdfReader(str(pdf_path)).pages, start=1):
            # Keep readable source text as-is for citations and evaluation.
            text = page.extract_text() or ""
            # Count query words found in this page without LLM rewriting.
            score = len(query_terms.intersection(re.findall(r"[a-z0-9]+", text.casefold())))
            # Return only pages that contain evidence matching the request.
            if score:
                results.append({"text": text[:700], "document_id": record["document_id"], "title": record["title"], "source_type": record["source_type"], "section": page_number, "access_level": record["access_level"], "match_count": score})
    # Sort highest direct term matches first with stable ID and page tie breaks.
    results.sort(key=lambda item: (-item["match_count"], item["document_id"], item["section"]))
    # Return no more than the explicitly requested result count.
    return results[:top_k]


# Search indexed passages first, then use the local PDF corpus when needed.
def search_knowledge(query: str, source_types: list[str] | None = None, top_k: int = 5, role: str = "claims_officer") -> dict[str, Any]:
    # Fail closed when an unrecognized role requests knowledge.
    if role not in {"claims_officer", "claims_reviewer"}:
        return {"ok": False, "error_code": "PERMISSION_DENIED", "results": []}
    # Keep query length and result count within simple tool limits.
    if not query.strip() or len(query) > 500 or not 1 <= top_k <= 5:
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "query must be 1–500 characters and top_k must be 1–5", "results": []}
    # Allow only the three source categories in the local synthetic pack.
    allowed_types = {"policy", "sop", "historical_claim"}
    if source_types is not None and not set(source_types).issubset(allowed_types):
        return {"ok": False, "error_code": "INVALID_ARGUMENT", "message": "source_types contains an unsupported value", "results": []}
    # Import hybrid retrieval only when the indexed database is configured.
    from knowledge_hub.retrieval import hybrid_search
    # Open the Pavan claims collection before using the older teaching corpus.
    from knowledge_hub.vector_store import open_vector_store
    # Create or reopen the separate motor-claims Chroma collection.
    claims_store = open_vector_store(collection_name="knowledgehub_claims")
    # Check whether the Day 40 pack ingestion has populated that collection.
    claims_records = claims_store.get(include=[])
    # Prefer the full claims pack, otherwise use the original Day 32 collection.
    selected_store = claims_store if claims_records.get("ids") else None
    # Search the selected Chroma collection and BM25 corpus with a small candidate cap.
    documents = hybrid_search(query, limit=top_k, candidate_limit=20, store=selected_store)
    # Keep only passages with known provenance and permitted source category.
    results = []
    for document in documents:
        # Read attached source fields without inferring missing access data.
        metadata = document.metadata
        # Unknown source categories are denied instead of returned to the user.
        if metadata.get("source_type") not in allowed_types:
            continue
        # Restrict historical claim details to a reviewer role.
        if metadata.get("source_type") == "historical_claim" and role != "claims_reviewer":
            continue
        # Apply any requested type filter before returning passage text.
        if source_types and metadata.get("source_type") not in source_types:
            continue
        # Keep a short passage with document and page provenance.
        results.append({"text": document.page_content[:700], "document_id": metadata.get("document_id", metadata.get("source_id", "unknown")), "source_type": metadata["source_type"], "section": metadata.get("section", metadata.get("page_number", "unknown")), "access_level": metadata.get("access_level", "unknown")})
    # Fall back to local source PDFs when the collection has no matching corpus.
    if not results:
        try:
            results = search_synthetic_pack(query, source_types, top_k, role)
        except PermissionError:
            return {"ok": False, "error_code": "PERMISSION_DENIED", "results": []}
    # Return structured cited results instead of an ungrounded generated answer.
    return {"ok": True, "results": results, "role": role}
