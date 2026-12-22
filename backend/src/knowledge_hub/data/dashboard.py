"""Build role-scoped overview rows from local claim and review records."""

from knowledge_hub.data.claim_intake import list_submissions
from knowledge_hub.data.claims_data import get_all_claims
from knowledge_hub.data.reviews import latest_review_statuses, pending_reviews


def dashboard_records(role: str, customer_id: str | None = None) -> list[dict]:
    """Include each registered request once, under its new claim number."""
    if role == "customer" and not customer_id:
        return []
    owner = customer_id if role == "customer" else None
    rows = get_all_claims(owner)
    if role != "claims_reviewer":
        pending = [row for row in list_submissions(customer_id=owner) if not row["claim_id"]]
        rows = pending + rows
    if role == "claims_reviewer":
        queue = pending_reviews()
        rows = [row for row in rows if row.get("claim_id") in queue]
        statuses = {claim_id: "awaiting_review" for claim_id in queue}
    else:
        statuses = latest_review_statuses([row["claim_id"] for row in rows if row.get("claim_id")])

    records = []
    for row in rows:
        claim_id = row.get("claim_id")
        status = statuses.get(claim_id) or row.get("claim_status") or row["status"]
        request_id = row.get("submission_id") or row.get("id")
        records.append({
            "Claim": claim_id or "—",
            "Request": f"SUB-{request_id:05d}" if request_id else "—",
            "Incident": row["incident_date"],
            "Vehicle": row["vehicle_type"].title().replace("Suv", "SUV"),
            "Damage": row["damage_type"].replace("_", " ").title(),
            "Status": status.replace("_", " ").capitalize(),
            "Policy": row["policy_number"],
            "Source": "Customer" if request_id else "Sample",
        })
    return records
