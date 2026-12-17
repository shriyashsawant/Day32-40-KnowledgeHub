"""Answer explicit, single-purpose requests using local records and templates."""

import re

from knowledge_hub.claims import calculate_estimate, lookup_policy_coverage, search_synthetic_pack
from knowledge_hub.data.claims_data import get_all_claims, get_claim, get_policy, load_json
from knowledge_hub.data.claim_intake import (
    get_registered_claim,
    list_registered_claims,
    registered_policy_numbers,
)


def reply(answer, *references, route="local"):
    sources = [{"source": name, "page": key} for name, key in references]
    return {"answer": answer, "route": route, "sources": sources}


def claim_reference(claim):
    registered = claim.get("record_source") == "registered_claims"
    return ("registered_claims.sqlite" if registered else "claims.json", claim["claim_id"])


def estimate_reply(damage, vehicle, severity, *references):
    result = calculate_estimate(damage, vehicle, severity)
    if not result["ok"]:
        return reply(result["message"], *references)
    return reply(
        f"Indicative repair cost for {damage.replace('_', ' ')} "
        f"({vehicle}, {severity}): {result['currency']} {result['total']:,.2f} "
        f"including tax. This is not a payout decision.",
        *references, ("rate_card.json", result["rate_card_id"]),
    )


def direct_answer(question: str, role: str, customer_id: str | None) -> dict | None:
    """Full matches keep compound questions and ambiguous follow-ups with the agent."""
    if role not in {"customer", "claims_officer", "claims_reviewer"}:
        raise PermissionError("Unknown role")
    if role == "customer" and not (customer_id or "").strip():
        raise ValueError("A selected customer ID is required for customer chat.")
    owner = customer_id if role == "customer" else None
    text = " ".join(question.lower().split()).rstrip("?.!").removeprefix("please ")

    if text in {"hi", "hello", "hey", "help"}:
        return reply("Hello! Try ‘list claims’, ‘check coverage for CLM-1001’ or "
                     "‘estimate repair cost for CLM-1001’.", route="greeting")

    search = re.fullmatch(r"search (?:documents |pdfs )?(?:for )?(.+)", text)
    if search:
        pages = search_synthetic_pack(search[1], top_k=3, role=role)
        if not pages:
            return reply("No keyword matches. Try different terms.")
        excerpts = [
            f"**{page['document_id']} · page {page['section']}**\n\n{page['text']}"
            for page in pages
        ]
        references = [(page["document_id"], str(page["section"])) for page in pages]
        return reply("PDF keyword matches\n\n" + "\n\n".join(excerpts), *references)

    if re.fullmatch(r"(?:list|show|what are) (?:all |my |all the )?claims", text):
        claims = list_registered_claims(owner) if owner else get_all_claims()
        if not claims:
            return reply("No registered claims found.")
        rows = [f"- {c['claim_id']} · {c['damage_type']} · {c['claim_status']}" for c in claims]
        return reply("\n".join(rows), *map(claim_reference, claims))

    policy = re.fullmatch(r"(?:show |lookup |look up |get )?(?:policy )?(policy-\d+)", text)
    if policy:
        number = policy[1].upper()
        if owner and number not in registered_policy_numbers(owner):
            return reply("No matching policy available.")
        record = get_policy(number)
        if not record:
            return reply("No matching policy available.")
        return reply(
            f"{number} · {record['policy_type']} · {record['status']} · "
            f"{record['effective_date']} to {record['expiry_date']}. "
            f"Cancellation date: {record.get('cancelled_effective_date') or 'none recorded'}.",
            ("policies.json", number),
        )

    match = re.fullmatch(
        r"(?:show |get |check |lookup |look up |what is |what's |is )?(?:the )?"
        r"(?:claim )?(?:(status|coverage|estimate|repair cost|estimate repair cost|missing evidence)"
        r" (?:for |of |on )?)?(?:claim )?(clm-\d+)"
        r"(?: (covered|coverage|status|estimate|repair cost|missing evidence))?", text
    )
    if match:
        before, identifier, after = match.groups()
        if (before and after) or (text.startswith("is ") and after != "covered"):
            return None
        intent = before or after
        identifier = identifier.upper()
        claim = get_registered_claim(identifier, owner) if owner else get_claim(identifier)
        if not claim:
            return reply(f"No matching claim available for {identifier}.")
        ref = claim_reference(claim)
        if intent in {"coverage", "covered"}:
            result = lookup_policy_coverage(
                claim["policy_number"], claim["incident_date"], claim["damage_type"]
            )
            if not result["ok"]:
                return reply(result["message"], ref)
            rule = result["rule_ids"][0]
            return reply(
                f"{identifier} · {result['coverage_result']} ({rule}). {result['reason']}",
                ref, ("policies.json", claim["policy_number"]), ("coverage_rules.json", rule),
            )
        if intent in {"estimate", "repair cost", "estimate repair cost"}:
            return estimate_reply(claim["damage_type"], claim["vehicle_type"],
                                  claim.get("severity") or "moderate", ref)
        missing = ", ".join(claim.get("evidence_missing", [])) or "none listed"
        return reply(
            f"{identifier} · {claim['claim_status']} · {claim['policy_number']} · "
            f"{claim['damage_type']}. Missing evidence: {missing}.", ref,
        )

    estimate = re.fullmatch(
        r"(?:estimate(?: repair cost)?|repair cost|how much to repair) (?:for )?"
        r"(.+?) (?:on |for )?(?:a |an )?(sedan|hatchback|suv)", text
    )
    if estimate:
        card = load_json("structured_data/rate_card.json")
        damage = estimate[1].replace(" ", "_").replace("-", "_")
        vehicles = {v.lower(): v for v in card["labour_rate_per_hour"]}
        if damage in card["damage_types"] and estimate[2] in vehicles:
            return estimate_reply(damage, vehicles[estimate[2]], "moderate")
    return None
