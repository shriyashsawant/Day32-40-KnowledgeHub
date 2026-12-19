"""Claim history shared by the three workspaces."""

import streamlit as st

from knowledge_hub.data.claim_intake import CUSTOMERS, assign_customer, list_submissions
from knowledge_hub.data.claim_timeline import customer_response, timeline


def show_timeline(claim_id=None, submission_id=None, customer_id=None):
    events, latest = timeline(claim_id, submission_id, customer_id)
    with st.expander("Status timeline", expanded=bool(customer_id)):
        if not events:
            st.caption("Preloaded example · No workflow events yet")
        for date, label, note in events:
            st.text(f"{date[:16].replace('T', ' ')} UTC   ·   {label}" if date else f"Date unavailable · {label}")
            if note:
                st.text(note)
    return latest


def customer_history(records, customer_id):
    records = sorted(records, key=lambda row: row["Status"] != "More information requested")
    options = {row["Request"] + " · " + row["Claim"]: row for row in records}
    selected = st.selectbox("Request history and replies", list(options))
    row = options[selected]
    latest = show_timeline(submission_id=int(row["Request"][4:]), customer_id=customer_id)
    if row["Status"] == "More information requested":
        st.info("Check the requested items above. Your reply goes to the officer for reassessment.")
        reply = st.text_area("Additional information", max_chars=2000, key=f"reply_{latest}")
        if st.button("Send information"):
            try:
                customer_response(row["Claim"], latest, customer_id, reply)
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def render_assignment():
    st.header("Assign legacy requests")
    rows = list_submissions(customer_id="unassigned")
    if not rows:
        st.info("All requests have an owner.")
        return
    requests = {row["id"]: row for row in rows}
    number = st.selectbox("Unassigned request", list(requests), format_func=lambda i: f"SUB-{i:05d}")
    row = requests[number]
    st.write(row["policy_number"], row["incident_date"], row["claim_id"] or "Awaiting registration")
    owner = st.selectbox("Customer", CUSTOMERS, index=None, key=f"owner_{number}")
    confirmed = st.checkbox("I verified this customer should see the entire request history.",
                            key=f"verify_{number}_{owner}")
    if st.button("Assign request", disabled=not (owner and confirmed)):
        try:
            assign_customer(number, owner)
            st.rerun()
        except ValueError as error:
            st.error(str(error))
