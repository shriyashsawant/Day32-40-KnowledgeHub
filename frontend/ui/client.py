"""HTTP requests shared by the chat and review pages."""

import json
import os
import urllib.error
import urllib.request


def post(path: str, payload: dict) -> dict:
    base = os.getenv("KNOWLEDGEHUB_API_URL", "http://127.0.0.1:8001").rstrip("/")
    request = urllib.request.Request(
        base + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise RuntimeError(f"KnowledgeHub API returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"Check that the KnowledgeHub API is running at {base}.") from error


def run_rag_agent(question: str, role: str, customer_id: str, session_id: str):
    return post("/chat", {
        "question": question,
        "role": role,
        "customer_id": customer_id if role == "customer" else None,
        "session_id": session_id,
    })
