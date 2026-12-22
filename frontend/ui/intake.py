from datetime import date

import streamlit as st

from frontend.ui import client
from frontend.ui.client import send_for_assessment


def render_file_claim_page(customer_id: str) -> None:
    """Collect a small fictional claim-intake request from the customer."""
    st.header("File a claim")
    st.write("Enter the incident details and mark the documents currently available.")
    st.info("Training demo only. Do not enter real names, contact details, or claim information.")

    saved = st.session_state.get("submitted_request")
    if saved:
        st.success(saved["message"])
        if saved["missing"]:
            st.warning("Evidence not marked as available: " + ", ".join(saved["missing"]))
        if st.button("Start another request"):
            st.session_state.pop("submitted_request")
            st.rerun()
        return

    try:
        options = client.get("/intake/options", {"customer_id": customer_id})
        returned = client.get("/submissions", {
            "status": "needs_information", "customer_id": customer_id,
        }).get("submissions", [])
    except RuntimeError as error:
        st.error(str(error))
        return
    rate_card = options["rate_card"]
    evidence_options = options["evidence_options"]
    assets = options["assets"]
    assets_by_policy = {asset["policy_number"]: asset for asset in assets}
    submission_id = st.selectbox(
        "Request to update (or start a new one)",
        [None, *[item["id"] for item in returned]],
        format_func=lambda value: (
            "New claim request" if value is None else f"SUB-{value:05d}"
        ),
    )
    existing = next(
        (item for item in returned if item["id"] == submission_id), None
    )
    if existing:
        st.info("Officer's note: " + (existing.get("officer_note") or "Please update the details."))

    policy_numbers = options["policy_numbers"]
    policy_number = st.selectbox(
        "Your policy and insured vehicle",
        policy_numbers,
        index=policy_numbers.index(existing["policy_number"])
        if existing and existing["policy_number"] in policy_numbers else 0,
        format_func=lambda number: (
            f"{number} · {assets_by_policy[number]['vehicle_type']}"
        ),
    )
    vehicle_type = assets_by_policy[policy_number]["vehicle_type"]
    st.caption(f"Vehicle type from the selected policy: {vehicle_type}")
    damage_types = list(rate_card["damage_types"])
    severities = list(rate_card["severity_multiplier"])
    evidence_defaults = [
        item for item in (existing or {}).get("evidence_present", [])
        if item in evidence_options
    ]
    with st.form(f"customer_claim_form_{submission_id or 'new'}"):
        incident_date = st.date_input(
            "Incident date",
            value=date.fromisoformat(existing["incident_date"]) if existing else date.today(),
            max_value=date.today(),
        )
        damage_type = st.selectbox(
            "Damage type",
            damage_types,
            index=damage_types.index(existing["damage_type"]) if existing else 0,
        )
        severity = st.selectbox(
            "Reported severity",
            severities,
            index=severities.index(existing["severity"]) if existing else 0,
        )
        description = st.text_area(
            "Describe what happened", max_chars=1000,
            value=(existing or {}).get("description", ""),
            help="Use at least 20 characters and three words. The officer will review the description.",
        )
        claimed_amount = st.number_input(
            "Amount claimed (INR)", min_value=0.0, step=500.0,
            value=float((existing or {}).get("claimed_amount", 0)),
        )
        evidence = st.multiselect(
            "Documents available",
            list(evidence_options),
            format_func=lambda key: evidence_options[key],
            default=evidence_defaults,
        )
        submit_label = (
            "Update and resubmit" if existing else "Submit claim request"
        )
        submitted = st.form_submit_button(submit_label, type="primary")

    if submitted:
        try:
            submission = client.post("/submissions", {
                "policy_number": policy_number,
                "incident_date": incident_date.isoformat(),
                "vehicle_type": vehicle_type,
                "damage_type": damage_type,
                "severity": severity,
                "description": description,
                "claimed_amount": claimed_amount,
                "evidence_present": evidence,
                "submission_id": submission_id,
                "customer_id": customer_id,
            })
            result_text = (
                "updated and returned to the officer queue"
                if submission_id else
                "submitted for officer review"
            )
            st.session_state["submitted_request"] = {
                "message": f"Request SUB-{submission['id']:05d} {result_text}. Track it in Overview.",
                "missing": [evidence_options[item] for item in submission["evidence_missing"]],
            }
            st.rerun()
        except (ValueError, FileNotFoundError, RuntimeError) as error:
            st.error(str(error))


def render_intake_page() -> None:
    """Let an officer check a submission and explicitly register or hold it."""
    st.header("Pending requests")
    st.write("Each SUB- number identifies a customer request. Register it to create a CLM- number, or return it for more information.")
    notice = st.session_state.pop("intake_notice", None)
    if notice:
        st.success(notice)
    failure = st.session_state.pop("assessment_failure", None)
    if failure:
        st.warning(failure)
    try:
        options = client.get("/intake/options")
        evidence_options = options["evidence_options"]
        submissions = client.get("/submissions", {"status": "submitted"}).get("submissions", [])
    except RuntimeError as error:
        st.error(str(error))
        return
    if not submissions:
        st.info("No new customer submissions are waiting for officer review.")
        return

    requested = st.session_state.pop("selected_request", None)
    requests = {row["id"]: row for row in submissions}
    ids = list(requests)
    labels = {
        number: f"SUB-{number:05d} · {row['customer_id']} · {row['policy_number']}"
        for number, row in requests.items()
    }
    if st.session_state.get("intake_request_id") not in ids:
        st.session_state.pop("intake_request_id", None)
    if requested in ids:
        st.session_state["intake_request_id"] = requested
    selected_id = st.selectbox(
        "Select a request",
        ids,
        key="intake_request_id",
        format_func=labels.get,
    )
    submission = requests[selected_id]
    try:
        policy_check = client.get(f"/policies/{submission['policy_number']}/check", {
            "incident_date": submission["incident_date"],
            "damage_type": submission["damage_type"],
        })
    except RuntimeError as error:
        st.error(str(error))
        return
    policy = policy_check["policy"]
    coverage = policy_check["coverage"]

    st.subheader(f"SUB-{selected_id:05d} · Customer-submitted details")
    submitted = submission["created_at"][:23].replace("T", " ")
    st.caption(f"Submitted on {submitted} UTC")

    # Identical incidents can be separate submissions. Never merge them automatically.
    fields = ("customer_id", "policy_number", "incident_date", "vehicle_type", "damage_type",
              "severity", "claimed_amount", "description", "evidence_present", "evidence_missing")
    matches = [
        f"SUB-{row['id']:05d}" for row in submissions
        if row["id"] != selected_id and all(row[key] == submission[key] for key in fields)
    ]
    if matches:
        st.info("Other pending requests from this customer have identical details: " + ", ".join(matches))
    st.write(f"Policy: {submission['policy_number']} · {policy['policy_type'] if policy else 'not found'}")
    st.write(f"Customer ID: {submission['customer_id']}")
    st.write(f"Incident date: {submission['incident_date']}")
    st.write(
        f"Vehicle: {submission['vehicle_type']} · Damage: {submission['damage_type']} · "
        f"Reported severity: {submission['severity']}"
    )
    st.write(f"Amount claimed: INR {submission['claimed_amount']:,.2f}")
    st.write("Description: " + submission["description"])
    present = [evidence_options.get(item, item) for item in submission["evidence_present"]]
    missing = [evidence_options.get(item, item) for item in submission["evidence_missing"]]
    st.write("Marked available: " + (", ".join(present) if present else "None"))
    st.write("Checklist gaps: " + (", ".join(missing) if missing else "None"))
    if missing:
        st.warning(
            "This request cannot be registered while required evidence is missing. "
            "Hold it and ask the customer to update the request."
        )

    st.subheader("Preliminary policy check")
    period = coverage.get("policy_period")
    if period:
        st.write(f"Policy period: {period['effective_date']} to {period['expiry_date']}")
    else:
        st.warning(coverage.get("message", "Policy dates unavailable."))
    result = coverage.get("coverage_result", "unknown")
    if result == "not_covered":
        st.warning(
            f"Sample rules indicate '{result}': {coverage.get('reason', '')} "
            "This is a review flag, not an automatic rejection."
        )
    else:
        st.info(
            f"Sample rules indicate '{result}': {coverage.get('reason', '')} "
            "This is not a final coverage decision."
        )

    with st.form(f"officer_intake_{selected_id}"):
        officer_note = st.text_area(
            "Officer's check / note",
            help="Record what you checked before registration or follow-up.",
        )
        confirm = False
        if not missing:
            confirm = st.checkbox("I reviewed the submitted details and policy check.")
        action = st.radio(
            "Intake action",
            ["needs_information"] if missing else ["register", "needs_information"],
            format_func=lambda value: {
                "register": "Register and send for assessment",
                "needs_information": "Hold and request more information",
            }[value],
        )
        save_action = st.form_submit_button("Save intake decision", type="primary")

    if save_action:
        try:
            if action == "register":
                if not confirm:
                    raise ValueError("Confirm that you reviewed the details before registration.")
                claim = client.post(f"/submissions/{selected_id}/register", {
                    "officer_note": officer_note,
                })
                claim_id = claim["claim_id"]
                st.session_state["recent_claim_id"] = claim_id
                notice = f"Registered SUB-{selected_id:05d} as {claim_id}."
                try:
                    with st.spinner("Preparing the preliminary report…", show_time=True):
                        notice += " " + send_for_assessment(claim_id)
                except RuntimeError as error:
                    st.session_state["assessment_failure"] = (
                        f"Assessment unconfirmed. Open Claim records to retry {claim_id}. {error}"
                    )
                st.session_state["intake_notice"] = notice
            else:
                client.post(f"/submissions/{selected_id}/hold", {"officer_note": officer_note})
                st.session_state["intake_notice"] = f"Returned SUB-{selected_id:05d} to the customer for more information."
            st.rerun()
        except (ValueError, RuntimeError) as error:
            st.error(str(error))
