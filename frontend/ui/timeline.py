import streamlit as st
from frontend.ui import client


def show_timeline(claim_id=None, submission_id=None, customer_id=None):
    """Show the history of one request or claim and return its latest review ID."""
    try:
        result = client.get("/timeline", {
            "claim_id": claim_id,
            "submission_id": submission_id,
            "customer_id": customer_id,
        })
    except RuntimeError as error:
        st.error(str(error))
        return None
    events = result.get("events", [])
    latest = result.get("latest_review_id")
    with st.expander("Status timeline", expanded=bool(customer_id)):
        if not events:
            st.caption("Preloaded example · No workflow events yet")
        for item in events:
            date = item["date"]
            label = item["label"]
            note = item["note"]
            st.text(f"{date[:16].replace('T', ' ')} UTC   ·   {label}" if date else f"Date unavailable · {label}")
            if note:
                st.text(note)
    return latest


def customer_history(records, customer_id):
    """Show customer requests and collect replies to outstanding information requests."""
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
                client.post(f"/claims/{row['Claim']}/customer-response", {
                    "review_id": latest,
                    "customer_id": customer_id,
                    "reply": reply,
                })
                st.rerun()
            except (ValueError, RuntimeError) as error:
                st.error(str(error))
