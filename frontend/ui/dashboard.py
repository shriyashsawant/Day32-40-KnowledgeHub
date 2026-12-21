"""Show each role its claims, open requests and review progress."""

from collections import Counter
from html import escape

import streamlit as st
from frontend.ui.claim_timeline import customer_history

from knowledge_hub.data.claim_intake import list_submissions
from knowledge_hub.data.claim_and_policy_records import get_all_claims
from knowledge_hub.data.review_records import latest_review_statuses, pending_reviews

COLORS = ["#087A69", "#367DA9", "#D48824", "#8262B2", "#C45561", "#5F737F", "#53A8B5", "#97633F", "#596AB5", "#91496D"]


def dashboard_records(role: str, customer_id: str) -> list[dict]:
    """Include each registered request once, under its new claim number."""
    if role == "customer" and not customer_id:
        return []
    owner = customer_id if role == "customer" else None
    rows = get_all_claims(owner)
    if role != "claims_reviewer":
        # Registered requests already appear as claims.
        pending = [row for row in list_submissions(customer_id=owner) if not row["claim_id"]]
        rows = pending + rows
    # Only an open review request puts a claim in the reviewer queue.
    if role == "claims_reviewer":
        queue = pending_reviews()
        rows = [row for row in rows if row.get("claim_id") in queue]
        statuses = {claim_id: "awaiting_review" for claim_id in queue}
    else:
        statuses = latest_review_statuses([row["claim_id"] for row in rows if row.get("claim_id")])
    records = []
    for row in rows:
        claim = row.get("claim_id")
        status = statuses.get(claim) or row.get("claim_status") or row["status"]
        request_id = row.get("submission_id") or row.get("id")
        source = "Customer" if request_id else "Sample"
        records.append({
            "Claim": claim or "—",
            "Request": f"SUB-{request_id:05d}" if request_id else "—",
            "Incident": row["incident_date"],
            "Vehicle": row["vehicle_type"].title().replace("Suv", "SUV"),
            "Damage": row["damage_type"].replace("_", " ").title(),
            "Status": status.replace("_", " ").capitalize(),
            "Policy": row["policy_number"],
            "Source": source,
        })
    return records


def _card(title, value, color):
    return f"""<div class="kh-card">
        <small><i class="kh-dot" style="--color:{color}"></i>{title}</small>
        <div class="kh-total">{value}</div></div>"""


def _charts(records, reviewer=False):
    """Display counts alongside both charts so colors are optional."""
    group = "Vehicle" if reviewer else "Status"
    chart_title = "Pending reviews by vehicle" if reviewer else "Claims and requests by status"
    statuses = Counter(row[group] for row in records)
    damage = Counter(row["Damage"] for row in records)
    stops, legend, bars = [], [], []
    start = 0
    for i, (status, count) in enumerate(statuses.most_common()):
        color = COLORS[i % len(COLORS)]
        end = start + count / len(records) * 100
        stops.append(f"{color} {start}% {end}%")
        start = end
        legend.append(f'<div class="kh-line"><span><i class="kh-dot" style="--color:{color}"></i>'
                      f'{escape(status)}</span><b>{count}</b></div>')
    for label, count in damage.most_common(5):
        bars.append(f'<div class="kh-line">{escape(label)}<b>{count}</b></div>'
                    f'<div class="kh-track"><div style="width:{count / max(damage.values()) * 100}%"></div></div>')
    st.html(f"""
        <div class="kh-charts">
          <div class="kh-card"><strong>{chart_title}</strong>
            <div class="kh-row">
              <div class="kh-ring" style="background:conic-gradient({','.join(stops)})">
                <div class="kh-center"><div class="kh-total">{len(records)}</div><small>Total</small></div>
              </div>
              <div class="kh-legend">{''.join(legend)}</div>
            </div>
          </div>
          <div class="kh-card"><strong>Most reported damage</strong>{''.join(bars)}</div>
        </div>""")


def go_to(page):
    st.session_state["navigation"] = page


def open_record(role, records):
    """Navigate from the selected table row to its role-specific screen."""
    selected = st.session_state["overview_table"]["selection"]["rows"]
    if not selected:
        return
    record = records[selected[0]]
    if record["Claim"] != "—":
        if role == "claims_officer":
            st.session_state["recent_claim_id"] = record["Claim"]
            go_to("Claim records")
        else:
            st.session_state["review_claim_id"] = record["Claim"]
            go_to("Review")
    elif role == "claims_officer" and record["Status"] == "Submitted":
        st.session_state["selected_request"] = int(record["Request"].split("-")[1])
        go_to("Pending requests")


def render_dashboard(role: str, customer_id: str):
    customer = role == "customer"
    reviewer = role == "claims_reviewer"
    title, action = st.columns([3, 1])
    titles = {"customer": "My claims", "claims_officer": "Claims overview", "claims_reviewer": "Review queue"}
    title.header(titles[role])
    target = {"customer": "File a claim", "claims_officer": "Pending requests", "claims_reviewer": "Review"}[role]
    action.button(target, on_click=go_to, args=(target,), type="primary", width="stretch")
    records = dashboard_records(role, customer_id)
    if reviewer and not records:
        st.info("No claims are awaiting review. Completed reviews are available in History.")
        return
    if not records:
        st.html("""<div class="kh-welcome"><strong>No claims filed yet</strong>
            <p>Start with your policy number, incident date and a description of the damage.
            You can submit a request even if you still need to collect evidence.</p></div>""")
        st.subheader("What happens next")
        for col, (step, detail) in zip(st.columns(3), [
            ("01  File a request", "Describe the incident and mark the evidence you have."),
            ("02  Officer check", "Check here if an officer asks you for more details."),
            ("03  Claim review", "Once registered, your claim number and status appear here."),
        ]):
            with col.container(border=True):
                st.markdown(f"**{step}**")
                st.write(detail)
        st.button("Ask about required evidence", on_click=go_to, args=("Chat",))
        return
    if not customer:
        source = st.radio("Source", ["All", *sorted({r["Source"] for r in records})], horizontal=True)
        if source != "All":
            records = [row for row in records if row["Source"] == source]
    count = Counter(row["Status"] for row in records)
    claims = sum(row["Claim"] != "—" for row in records)
    if reviewer:
        st.caption(f"{claims} awaiting decision · Open History for completed reviews.")
    else:
        st.html('<div class="kh-cards">' +
                _card("Claim records", claims, COLORS[0]) +
                _card("Pending registration", count["Submitted"], COLORS[1]) +
                _card("Awaiting decision", count["Awaiting review"], COLORS[2]) + '</div>')
    _charts(records, reviewer)
    st.subheader("Claims awaiting decision" if reviewer else "Claims and requests")
    if role == "claims_officer":
        st.caption("Includes sample claims and customer submissions. Registered requests appear once with both IDs.")
    if customer and count["More information requested"]:
        st.info("A reviewer needs more information. Select the claim under Request history and replies.")
    if customer and count["Needs information"]:
        st.info("An officer needs more details. Open File a claim and select the request to update it.")
    search, filters = (st, None) if reviewer else st.columns([2, 1])
    term = search.text_input("Find a record", placeholder="Claim, request, policy or damage", label_visibility="collapsed")
    status = "All statuses" if reviewer else filters.selectbox("Filter by status", ["All statuses", *sorted(count)], label_visibility="collapsed")
    visible = [row for row in records if (status == "All statuses" or row["Status"] == status)
               and term.strip().casefold() in " ".join(row.values()).casefold()]
    if visible:
        if customer:
            st.dataframe(visible, hide_index=True, width="stretch")
            customer_history(visible, customer_id)
        else:
            hint = " or a submitted request to open intake" if role == "claims_officer" else ""
            st.caption(f"Select a claim to open its details{hint}.")
            st.dataframe(visible, hide_index=True, width="stretch", key="overview_table",
                         selection_mode="single-row", on_select=lambda: open_record(role, visible))
    else:
        st.info("No matches. Clear the search or choose another status.")
