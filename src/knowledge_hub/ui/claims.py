import streamlit as st

from knowledge_hub.claims import calculate_estimate, lookup_policy_coverage
from knowledge_hub.data.claims_data import get_all_claims


def render_claims_page() -> None:
    st.header("Claims")
    st.write("Browse seeded claims and claims registered from customer submissions.")

    try:
        claims = get_all_claims()
    except FileNotFoundError:
        st.error("Claims data file is missing.")
        return

    claim_ids = [c["claim_id"] for c in claims]
    claim_id = st.selectbox("Select a claim", claim_ids, index=0)
    claim = next((c for c in claims if c["claim_id"] == claim_id), None)

    if not claim:
        st.error("Claim not found.")
        return

    st.subheader("Claim details")
    c1, c2, c3 = st.columns(3)
    c1.write("Claim ID: " + claim["claim_id"])
    c2.write("Policy number: " + claim["policy_number"])
    c3.write("Vehicle type: " + claim["vehicle_type"])
    c4, c5, c6 = st.columns(3)
    c4.write("Damage type: " + claim["damage_type"])
    c5.write("Severity: " + claim["severity"])
    c6.write("Incident date: " + claim["incident_date"])
    st.write("Description: " + claim["reported_description"])
    st.write("Claim status: " + claim["claim_status"])
    st.write("Evidence on file: " + ", ".join(claim.get("evidence_present", [])) or "None")
    st.write("Missing information: " + ", ".join(claim.get("evidence_missing", [])) or "None")

    st.divider()
    st.subheader("Coverage check")
    try:
        coverage_result = lookup_policy_coverage(claim["policy_number"], claim["incident_date"], claim["damage_type"])
        v1, v2 = st.columns(2)
        v1.write("Coverage result: " + str(coverage_result.get("coverage_result", "unknown")))
        rule_ids = coverage_result.get("rule_ids", [])
        v2.write("Rule applied: " + (rule_ids[0] if rule_ids else "none"))
        st.write("Reason: " + coverage_result.get("reason", "No reason recorded."))
    except Exception as error:
        st.error("Coverage check failed: " + str(error))

    st.divider()
    st.subheader("Repair estimate")
    try:
        estimate = calculate_estimate(claim["damage_type"], claim["vehicle_type"], claim.get("severity", "moderate"))
        if estimate.get("ok"):
            e1, e2, e3 = st.columns(3)
            e1.write("Total: " + estimate.get("currency", "") + " " + str(estimate.get("total", 0)))
            e2.write("Labour: " + estimate.get("currency", "") + " " + str(estimate.get("labour", 0)))
            e3.write("Tax: " + estimate.get("currency", "") + " " + str(estimate.get("tax", 0)))
            st.write("Parts:")
            for item in estimate.get("line_items", []):
                st.write("- " + item["item"] + ": " + estimate.get("currency", "") + str(item["amount"]))
            with st.expander("How this estimate was calculated"):
                for note in estimate.get("assumptions", []):
                    st.write("- " + note)
        else:
            st.warning("Estimate could not be calculated: " + estimate.get("message", "unknown error"))
    except Exception as error:
        st.error("Estimate calculation failed: " + str(error))
