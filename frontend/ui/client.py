"""HTTP requests shared by the chat and review pages."""

import json
import os
import urllib.error
import urllib.request

import streamlit as st


def post(path: str, payload: dict, *, authenticated: bool = True) -> dict:
    """Send JSON to FastAPI and show a short message when the service fails."""
    base = os.getenv("KNOWLEDGEHUB_API_URL", "http://127.0.0.1:8001").rstrip("/")
    headers = {"Content-Type": "application/json"}
    token = st.session_state.get("access_token") if authenticated else None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(
        base + path, data=json.dumps(payload).encode(),
        headers=headers, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404 and path == "/auth/login":
            raise RuntimeError("Sign-in is missing from this API. Restart KnowledgeHub with ./run.sh.") from error
        if error.code == 401:
            if path == "/auth/login":
                raise RuntimeError("Incorrect username or password.") from error
            st.session_state.clear()
            raise RuntimeError("Your session expired. Please sign in again.") from error
        if error.code == 403:
            raise RuntimeError("Your account cannot perform this action.") from error
        if error.code == 409:
            raise RuntimeError("This record changed. Refresh the page and check its current status.") from error
        if error.code == 422:
            raise RuntimeError("Check the required fields and shorten long entries.") from error
        raise RuntimeError(f"Service request failed (HTTP {error.code}). Please try again.") from error
    except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as error:
        if isinstance(getattr(error, "reason", error), TimeoutError):
            raise RuntimeError("The service took too long. Refresh to check the result before retrying.") from error
        raise RuntimeError("Cannot reach KnowledgeHub. Check the API is running and retry.") from error


def login(username: str, password: str) -> dict:
    """Exchange username and password for a signed API token."""
    return post("/auth/login", {"username": username, "password": password}, authenticated=False)


def run_rag_agent(question: str, role: str, customer_id: str, session_id: str, retry_from=None):
    """Include the original message count only when retrying a question."""
    payload = {
        "question": question,
        "role": role,
        "customer_id": customer_id if role == "customer" else None,
        "session_id": session_id,
    }
    if retry_from is not None:
        payload["retry_from"] = retry_from
    return post("/chat", payload)


def send_for_assessment(claim_id: str, previous_review_id=None) -> str:
    """Start the preliminary assessment and confirm the reviewer handoff."""
    payload = {"previous_review_id": previous_review_id} if previous_review_id else {}
    result = post(f"/claims/{claim_id}/preliminary-assessment", payload)
    if not result.get("paused_for_review"):
        raise RuntimeError("The assessment did not reach the review queue.")
    return f"{claim_id} is awaiting reviewer decision (review #{result['review_request']['review_id']})."
