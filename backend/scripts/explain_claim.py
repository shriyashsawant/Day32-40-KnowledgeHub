import argparse

from knowledge_hub.claims import (
    calculate_estimate,
    lookup_policy_coverage,
    route_claim,
    search_synthetic_pack,
)
from knowledge_hub.data.claims_data import load_json


def explain(claim: dict) -> None:
    """Show the claim, coverage rules, evidence and estimate without saving a review."""
    damage = claim["damage_type"]
    print(f"1. Record | {claim['claim_id']} | {claim['reported_description']}")
    print(f"   {claim['policy_number']} | {claim['incident_date']} | {damage}")

    policies = {row["policy_number"]: row for row in load_json("structured_data/policies.json")}
    coverage = lookup_policy_coverage(
        claim["policy_number"], claim["incident_date"], damage, policy_lookup=policies.get
    )
    if not coverage["ok"]:
        print(f"2. Coverage check failed | {coverage['message']}")
        return
    print(f"2. Coverage | {coverage['coverage_result']} | {coverage['rule_ids'][0]}")
    print(f"   {coverage['reason']}")

    query = f"{damage} accident evidence claim inspection"
    print(f"3. PDF keyword search (offline) | {query}")
    for page in search_synthetic_pack(query, ["policy", "sop"], top_k=2):
        print(f"   {page['document_id']} p. {page['section']} | {page['title']}")

    estimate = calculate_estimate(damage, claim["vehicle_type"], claim["severity"])
    print(f"4. Repair estimate | {claim['vehicle_type']} | {claim['severity']}")
    if estimate["ok"]:
        for item in estimate["line_items"]:
            print(f"   {item['item'].replace('_', ' ').capitalize()} {item['amount']:,.2f}")
        print(f"   Labour {estimate['labour']:,.2f} | Subtotal {estimate['subtotal']:,.2f} "
              f"+ tax {estimate['tax']:,.2f} = {estimate['currency']} {estimate['total']:,.2f}")
        print(f"   Source | rate_card.json · {estimate['rate_card_id']}")
    else:
        print(f"   {estimate['message']}")

    print(f"5. Recommendation | {route_claim(claim, coverage)}")
    print("   Missing evidence |", ", ".join(claim["evidence_missing"]) or "none listed")
    print("   A reviewer makes the decision. No review was created.")


if __name__ == "__main__":
    samples = {row["claim_id"]: row for row in load_json("structured_data/claims.json")}
    parser = argparse.ArgumentParser(description="Walk through a seeded claim locally, without a model, index or review writes.")
    parser.add_argument("claim_id", nargs="?", choices=samples, default="CLM-1001")
    explain(samples[parser.parse_args().claim_id])
