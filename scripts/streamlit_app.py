"""KnowledgeHub simple multi-page Streamlit UI.

Pages: Chat, Claims, Review, History.
User ID and Session ID set RBAC document access and chat memory.
Chat turns are sent to the FastAPI LangGraph service.
"""

import json
import os
import sqlite3
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

from knowledge_hub.settings import PROJECT_ROOT
from knowledge_hub.claims_data import load_json
from knowledge_hub.claims_service import lookup_policy_coverage
from knowledge_hub.assessment import build_assessment_graph, calculate_estimate
from knowledge_hub.reliability import (
    REVIEW_DB,
    create_review_request,
    record_review_decision,
    review_audit,
    review_audit_for_claim,
)
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

# ---------------------------------------------------------------------------
# Simple path helpers
# ---------------------------------------------------------------------------
DATA_ROOT = PROJECT_ROOT / "data" / "KnowledgeHub_Synthetic_Data_Pack"
CHAT_DB = PROJECT_ROOT / "data" / "knowledgehub_chat.sqlite"


def _connect_chat_db() -> sqlite3.Connection:
    Path(CHAT_DB).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(CHAT_DB, timeout=5)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS chat_sessions (session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS chat_messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, sources TEXT, created_at TEXT NOT NULL)"
    )
    connection.commit()
    return connection


def save_chat_session(session_id: str, user_id: str) -> None:
    with _connect_chat_db() as connection:
        if not connection.execute("SELECT 1 FROM chat_sessions WHERE session_id = ?", (session_id,)).fetchone():
            connection.execute(
                "INSERT INTO chat_sessions (session_id, user_id, created_at) VALUES (?, ?, ?)",
                (session_id, user_id, datetime.now(timezone.utc).isoformat()),
            )
            connection.commit()


def save_chat_message(session_id: str, role: str, content: str, sources: list | None = None) -> None:
    with _connect_chat_db() as connection:
        connection.execute(
            "INSERT INTO chat_messages (session_id, role, content, sources, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, json.dumps(sources or []), datetime.now(timezone.utc).isoformat()),
        )
        connection.commit()


def load_chat_messages(session_id: str) -> list[dict]:
    with _connect_chat_db() as connection:
        rows = connection.execute(
            "SELECT role, content, sources, created_at FROM chat_messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
    return [
        {"role": row[0], "content": row[1], "sources": json.loads(row[2]) if row[2] else []}
        for row in rows
    ]


def list_chat_sessions(user_id: str | None = None) -> list[dict]:
    with _connect_chat_db() as connection:
        if user_id:
            rows = connection.execute(
                "SELECT session_id, user_id, created_at FROM chat_sessions WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT session_id, user_id, created_at FROM chat_sessions ORDER BY created_at DESC"
            ).fetchall()
    return [{"session_id": row[0], "user_id": row[1], "created_at": row[2]} for row in rows]


# ---------------------------------------------------------------------------
# RBAC
# ---------------------------------------------------------------------------
def allowed_groups_for_user(user_id: str) -> list[str]:
    """Return the source_group values a user is allowed to read."""
    lower = user_id.strip().lower()
    if lower == "claims_reviewer":
        return ["shared", "claims_officer", "claims_reviewer"]
    if lower == "claims_officer":
        return ["shared", "claims_officer"]
    if lower == "customer":
        return ["shared"]
    return []


def run_rag_agent(question: str, user_id: str, allowed_groups: list[str]) -> dict:
    """Forward the browser turn to the FastAPI-hosted LangGraph agent."""
    role = user_id if user_id in {"customer", "claims_officer", "claims_reviewer"} else "customer"
    endpoint = os.getenv("KNOWLEDGEHUB_API_URL", "http://127.0.0.1:8001").rstrip("/") + "/chat"
    request = urllib.request.Request(
        endpoint,
        data=json.dumps({"question": question, "role": role}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"KnowledgeHub API returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(
            "KnowledgeHub API is unavailable. Start it with "
            "`python -m uvicorn knowledge_hub.api:app --host 127.0.0.1 --port 8001`."
        ) from error
    return {
        "answer": result.get("answer", "No answer generated."),
        "sources": result.get("sources", []),
        "route": result.get("route"),
    }


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def render_chat_page(user_id: str, session_id: str, allowed_groups: list[str]) -> None:
    st.header("Ask a question")
    st.write("Ask about insurance policies, claim procedures, or coverage rules.")

    messages = load_chat_messages(session_id)
    for message in messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            if message["sources"]:
                with st.expander("Sources"):
                    seen = set()
                    for source in message["sources"]:
                        key = (source.get("source", "unknown"), str(source.get("page", "unknown")))
                        if key in seen:
                            continue
                        seen.add(key)
                        label = source.get("source", "unknown")
                        suffix = str(source.get("page", "unknown"))
                        st.write("- " + label + ", " + suffix if label.endswith(".json") else "- " + label + ", page " + suffix)

    question = st.chat_input("Type your question here")
    if question:
        save_chat_message(session_id, "user", question)
        with st.chat_message("user"):
            st.write(question)

        try:
            result = run_rag_agent(question, user_id, allowed_groups)
            answer = result.get("answer", "No answer generated.")
            sources = result.get("sources", [])

            save_chat_message(session_id, "assistant", answer, sources)
            with st.chat_message("assistant"):
                st.write(answer)
                if sources:
                    with st.expander("Sources"):
                        seen = set()
                        for source in sources:
                            key = (source.get("source", "unknown"), str(source.get("page", "unknown")))
                            if key in seen:
                                continue
                            seen.add(key)
                            label = source.get("source", "unknown")
                            suffix = str(source.get("page", "unknown"))
                            st.write("- " + label + ", " + suffix if label.endswith(".json") else "- " + label + ", page " + suffix)
        except PermissionError as error:
            st.error(str(error))
        except Exception as error:
            st.error("Could not answer the question: " + str(error))


def render_claims_page() -> None:
    st.header("Claims")
    st.write("Browse synthetic claims and inspect coverage, evidence, and repair estimates.")

    try:
        claims = load_json("structured_data/claims.json")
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


def _paused_review_fields(graph_result: dict) -> tuple[dict, dict]:
    """Read interrupt data from top-level graph state across LangGraph versions."""
    nested_state = graph_result.get("state", {})
    report = graph_result.get("report", nested_state.get("report"))
    review_request = graph_result.get("review_request", nested_state.get("review_request"))
    if report is None or review_request is None:
        raise ValueError("Paused assessment did not include its report and review request.")
    return report, review_request


def render_review_page(user_id: str, session_id: str) -> None:
    st.header("Review decisions")
    st.write("Review pending claims and record a decision. Each decision is saved to the audit ledger.")

    try:
        claims = load_json("structured_data/claims.json")
    except FileNotFoundError:
        st.error("Claims data file is missing.")
        return

    claim_ids = [c["claim_id"] for c in claims]
    claim_id = st.selectbox("Claim to review", claim_ids, index=0)
    claim = next((c for c in claims if c["claim_id"] == claim_id), None)

    if not claim:
        st.error("Claim not found.")
        return

    if st.button("Prepare review", type="primary"):
        execution_id = "review-" + session_id + "-" + claim_id
        graph = build_assessment_graph(checkpointer=MemorySaver())
        graph_config = {"configurable": {"thread_id": execution_id}}
        try:
            paused_state = graph.invoke(
                {"claim_id": claim_id.strip(), "execution_id": execution_id}, graph_config
            )
            if paused_state.get("__interrupt__"):
                report, review_request = _paused_review_fields(paused_state)
                st.session_state["pending_review"] = {
                    "claim_id": claim_id,
                    "execution_id": execution_id,
                    "graph": graph,
                    "config": graph_config,
                    "report": report,
                    "review_request": review_request,
                }
                st.rerun()
            else:
                st.error("Claim could not be sent to review.")
        except Exception as error:
            st.error("Could not prepare review: " + str(error))

    pending = st.session_state.get("pending_review")
    if pending:
        report = pending["report"]
        st.divider()
        st.subheader("Preliminary report")
        r1, r2 = st.columns(2)
        r1.write("Claim ID: " + report.get("claim_id", ""))
        r2.write("Recommendation: " + str(report.get("recommendation", "—")).replace("_", " ").title())
        st.write("Coverage result: " + str(report.get("coverage_result", "—")))
        st.write("Summary: " + report.get("summary", "—"))

        estimate = report.get("estimate", {})
        if estimate and estimate.get("ok"):
            st.write("Estimate total: " + estimate.get("currency", "") + " " + str(estimate.get("total", 0)))

        st.write("Citations:")
        for citation in report.get("citations", []):
            st.write("- " + citation.get("document_id", "") + " section " + str(citation.get("section", "")))

        st.write("Evidence on file: " + ", ".join(report.get("evidence_present", [])) or "—")
        st.write("Missing information: " + ", ".join(report.get("missing_information", [])) or "—")

        st.divider()
        st.subheader("Your decision")
        with st.form("review_decision_form", border=True):
            reviewer_id = st.text_input("Reviewer ID", value=user_id or "")
            decision = st.selectbox(
                "Decision",
                ["approve", "override", "request_more_information"],
                format_func=lambda v: {
                    "approve": "Approve for progression",
                    "override": "Override recommendation",
                    "request_more_information": "Request more information",
                }[v],
            )
            reason = st.text_area("Reason (at least 10 characters)")
            new_recommendation = ""
            missing_items = ""
            if decision == "override":
                new_recommendation = st.text_input("New recommendation")
            if decision == "request_more_information":
                missing_items = st.text_input("Missing items (comma separated)")
            submit = st.form_submit_button("Save decision", type="primary")

        if submit:
            missing_list = [x.strip() for x in missing_items.split(",") if x.strip()]
            if not reviewer_id.strip() or len(reason.strip()) < 10:
                st.error("Enter a reviewer ID and a reason with at least 10 characters.")
            elif decision == "override" and not new_recommendation.strip():
                st.error("Enter the replacement recommendation for an override.")
            elif decision == "request_more_information" and not missing_list:
                st.error("List at least one missing item.")
            else:
                decision_data = {
                    "decision": decision,
                    "reviewer_id": reviewer_id.strip(),
                    "reason": reason.strip(),
                    "new_recommendation": new_recommendation.strip() or None,
                    "missing_items": missing_list,
                }
                try:
                    finished_state = pending["graph"].invoke(Command(resume=decision_data), pending["config"])
                    st.session_state["last_decision"] = finished_state
                    st.session_state["pending_review"] = None
                    st.rerun()
                except Exception as error:
                    st.error("Could not save decision: " + str(error))

    last = st.session_state.get("last_decision")
    if last:
        st.divider()
        st.subheader("Decision saved")
        record = last["reviewer_decision"]
        d1, d2 = st.columns(2)
        d1.write("Decision: " + str(record.get("decision", "—")).replace("_", " ").title())
        d2.write("Reviewer: " + record.get("reviewer_id", "—"))
        st.write("Status: " + record.get("new_status", "—"))
        st.write("Reason: " + record.get("reason", "—"))
        if record.get("new_recommendation"):
            st.write("New recommendation: " + record["new_recommendation"])
        if record.get("missing_items"):
            st.write("Missing items: " + ", ".join(record["missing_items"]))

        with st.expander("Audit trail"):
            audit = last["audit"]
            decisions = audit.get("decisions", []) if audit.get("ok") else []
            if decisions:
                for event in decisions:
                    st.write(event.get("created_at", "") + " | " + event.get("decision", "") + " | " + event.get("reviewer_id", "") + " | " + event.get("new_status", "") + " | " + event.get("reason", ""))
            else:
                st.write("No audit events recorded.")


def render_history_page(user_id: str) -> None:
    st.header("History")
    st.write("View past chat sessions and claim review decisions.")

    st.subheader("Chat sessions")
    sessions = list_chat_sessions(user_id if user_id else None)
    if sessions:
        for session in sessions:
            st.write("Session " + session["session_id"] + " — user " + session["user_id"] + " — " + session["created_at"])
    else:
        st.write("No chat sessions found.")

    st.divider()
    st.subheader("Claim review history")
    st.caption(
        "Each review is a prepared assessment request. Requests without a decision "
        "were started but have no reviewer outcome recorded."
    )
    claim_id = st.text_input("Claim ID for history", value="", placeholder="e.g. CLM-1004")
    if st.button("Show claim history"):
        history = review_audit_for_claim(claim_id.strip())
        reviews = history.get("reviews", []) if history.get("ok") else []
        if reviews:
            for review in reviews:
                request = review.get("request", {})
                decisions = review.get("decisions", [])
                status = decisions[-1].get("new_status", "decision_not_recorded") if decisions else "decision_not_recorded"
                with st.expander(
                    f"Review {review.get('review_id')} · {status.replace('_', ' ').title()} · "
                    f"{review.get('created_at', '')}"
                ):
                    st.markdown(f"**Claim:** {request.get('claim_id', '')}")
                    recommendation = request.get("recommendation", "not recorded")
                    st.markdown(
                        f"**Recommendation:** {recommendation.replace('_', ' ').title()}"
                    )
                    if not decisions:
                        st.info("No reviewer decision has been recorded for this request.")
                    for decision in decisions:
                        st.markdown("---")
                        st.markdown(
                            f"**Decision:** {decision.get('decision', '').replace('_', ' ').title()}"
                        )
                        st.markdown(f"**Reviewer:** {decision.get('reviewer_id', '—')}")
                        st.markdown(
                            f"**Status:** {decision.get('new_status', '—').replace('_', ' ').title()}"
                        )
                        st.markdown(f"**Date:** {decision.get('created_at', '—')}")
                        st.markdown(f"**Reason:** {decision.get('reason', '—')}")
        else:
            st.write("No review requests found for this claim.")


# ---------------------------------------------------------------------------
# App entry point
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(page_title="KnowledgeHub", layout="wide")
    st.title("KnowledgeHub")
    st.write("Synthetic claims and knowledge review system. All data is fictional and for training only.")

    with st.sidebar:
        st.header("User context")
        user_id = st.selectbox(
            "User ID",
            ["customer", "claims_officer", "claims_reviewer"],
            index=0,
            format_func=lambda role: {
                "customer": "Customer",
                "claims_officer": "Claims Officer",
                "claims_reviewer": "Claims Reviewer",
            }[role],
            help="Choose a demo persona",
        )
        if "session_id" not in st.session_state or not st.session_state["session_id"]:
            import uuid
            st.session_state["session_id"] = "sess-" + uuid.uuid4().hex[:8]
        st.text_input("Session ID (auto-generated)", value=st.session_state["session_id"], disabled=True)
        if st.button("Set context"):
            save_chat_session(st.session_state["session_id"], user_id)
            st.session_state["user_id"] = user_id
            st.success("Context saved.")

        user_id = st.session_state.get("user_id", user_id)
        session_id = st.session_state.get("session_id", "")
        allowed_groups = allowed_groups_for_user(user_id) if user_id else []
        st.write("Allowed groups: " + ", ".join(allowed_groups) if allowed_groups else "None (set User ID first)")

        st.divider()
        st.header("Pages")
        pages = {
            "customer": ["Chat"],
            "claims_officer": ["Chat", "Claims"],
            "claims_reviewer": ["Chat", "Review", "History"],
        }[user_id]
        page = st.radio("Go to", pages, index=0)

    if not user_id or not session_id:
        st.warning("Enter your User ID and Session ID in the sidebar to begin.")
        return

    if page == "Chat":
        render_chat_page(user_id, session_id, allowed_groups)
    elif page == "Claims":
        render_claims_page()
    elif page == "Review":
        render_review_page(user_id, session_id)
    elif page == "History":
        render_history_page(user_id)


if __name__ == "__main__":
    main()
