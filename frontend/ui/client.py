import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlencode

import streamlit as st


def api_url() -> str:
    """Return the base URL for the API and its local Swagger page."""
    return os.getenv("KNOWLEDGEHUB_API_URL", "http://127.0.0.1:8001").rstrip("/")


def _request(method: str, path: str, payload=None, params=None, authenticated=True) -> dict:
    """Send one authenticated HTTP request to FastAPI."""
    url = api_url() + path
    if params:
        url += "?" + urlencode({key: value for key, value in params.items() if value is not None})
    headers = {}
    token = st.session_state.get("access_token") if authenticated else None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if method == "POST":
        data = json.dumps(payload or {}).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            request_id = getattr(response, "headers", {}).get("X-Request-ID")
            if request_id:
                st.session_state["last_api_request_id"] = request_id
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


def get(path: str, params: dict | None = None) -> dict:
    """Read data through an authenticated FastAPI GET endpoint."""
    return _request("GET", path, params=params)


def post(path: str, payload: dict, *, authenticated: bool = True) -> dict:
    """Send JSON to FastAPI and show a short message when the service fails."""
    return _request("POST", path, payload=payload, authenticated=authenticated)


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
