"""A small Streamlit screen for the Day 40 synthetic claims review."""

# Import a UUID helper so every assessment gets its own graph thread.
from uuid import uuid4
# Import Streamlit for the simple local browser interface.
import streamlit as st
# Import LangGraph's resume command for the reviewer decision.
from langgraph.types import Command
# Keep the paused workflow in memory while this Streamlit process runs.
from langgraph.checkpoint.memory import MemorySaver
# Reuse the existing Day 40 graph and case audit functions.
from knowledge_hub.day40_release import build_assessment_graph
from knowledge_hub.day39_reliability import REVIEW_DB, review_audit_for_claim

# Configure the browser tab before drawing any page content.
st.set_page_config(page_title="KnowledgeHub review", page_icon="📄", layout="centered")

# Build the graph once per Streamlit user session.
if "assessment_graph" not in st.session_state:
    st.session_state.assessment_graph = build_assessment_graph(checkpointer=MemorySaver())
# Reserve a slot for the checkpoint that is waiting for a human decision.
if "active_review" not in st.session_state:
    st.session_state.active_review = None
# Reserve a slot for the last completed review response.
if "completed_review" not in st.session_state:
    st.session_state.completed_review = None

# Show a short explanation and keep all actions on one page.
st.title("KnowledgeHub claims review")
st.caption("Synthetic learning demo. The estimate is indicative and needs human review.")

# Start a new assessment from one synthetic claim identifier.
st.header("1. Prepare a report")
with st.form("assessment_form"):
    claim_id = st.text_input("Claim ID", value="CLM-1004")
    prepare_clicked = st.form_submit_button("Prepare report", type="primary")

# Run the graph and stop at its human-review interrupt.
if prepare_clicked:
    execution_id = f"streamlit-{uuid4().hex}"
    graph_config = {"configurable": {"thread_id": execution_id}}
    try:
        paused_state = st.session_state.assessment_graph.invoke(
            {"claim_id": claim_id.strip(), "execution_id": execution_id}, graph_config
        )
        if paused_state.get("__interrupt__"):
            st.session_state.active_review = {
                "execution_id": execution_id,
                "config": graph_config,
                "state": paused_state,
            }
            st.session_state.completed_review = None
        else:
            st.session_state.active_review = None
            st.error(paused_state.get("error", {}).get("message", "Claim was not found."))
    except Exception as error:
        st.error(f"Could not prepare this report: {error}")

# Display the preliminary report and collect the reviewer's explicit choice.
active_review = st.session_state.active_review
if active_review:
    paused_state = active_review["state"]
    report = paused_state["report"]
    st.header("2. Review the preliminary report")
    st.info(f"Review request #{paused_state['review_request']['review_id']} is waiting for a decision.")
    st.json(report)

    reviewer_id = st.text_input("Reviewer name or ID")
    decision = st.selectbox(
        "Decision",
        ["approve", "override", "request_more_information"],
        format_func=lambda value: {
            "approve": "Approve for progression",
            "override": "Override recommendation",
            "request_more_information": "Request more information",
        }[value],
    )
    reason = st.text_area("Reason (at least 10 characters)")
    new_recommendation = ""
    missing_items = ""
    if decision == "override":
        new_recommendation = st.text_input("New recommendation")
    if decision == "request_more_information":
        missing_items = st.text_input("Missing items (separate with commas)")
    submit_decision = st.button("Save reviewer decision", type="primary")

    # Validate the small form before resuming the checkpoint.
    if submit_decision:
        missing_list = [item.strip() for item in missing_items.split(",") if item.strip()]
        if not reviewer_id.strip() or len(reason.strip()) < 10:
            st.error("Enter a reviewer ID and a reason with at least 10 characters.")
        elif decision == "override" and not new_recommendation.strip():
            st.error("Enter the replacement recommendation for an override.")
        elif decision == "request_more_information" and not missing_list:
            st.error("List at least one missing item.")
        else:
            # Resume the same graph thread with only the reviewer's typed decision.
            decision_data = {
                "decision": decision,
                "reviewer_id": reviewer_id.strip(),
                "reason": reason.strip(),
                "new_recommendation": new_recommendation.strip() or None,
                "missing_items": missing_list,
            }
            try:
                finished_state = st.session_state.assessment_graph.invoke(
                    Command(resume=decision_data), active_review["config"]
                )
                st.session_state.completed_review = finished_state
                st.session_state.active_review = None
                st.rerun()
            except Exception as error:
                st.error(f"Could not save the decision: {error}")

# Show the recorded outcome after the reviewer submits it.
if st.session_state.completed_review:
    finished_state = st.session_state.completed_review
    st.header("3. Saved decision")
    st.success(f"Status: {finished_state['status']}")
    st.json(finished_state["reviewer_decision"])
    with st.expander("Audit timeline"):
        st.json(finished_state["audit"])

# Let a learner look up decisions already saved for a synthetic claim.
st.header("Case history")
with st.form("history_form"):
    history_claim_id = st.text_input("Claim ID for history", value="CLM-1004")
    history_clicked = st.form_submit_button("Show case history")
if history_clicked:
    if REVIEW_DB.exists():
        st.json(review_audit_for_claim(history_claim_id.strip()))
    else:
        st.info("No review history has been saved yet.")
