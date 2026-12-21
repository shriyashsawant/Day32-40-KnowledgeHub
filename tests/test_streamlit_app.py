"""Checks that the Streamlit chat delegates turns to FastAPI."""

import json

import pytest

from frontend import app
from frontend.ui import api_client as client, review_queue as review


@pytest.mark.parametrize("api_url", ["http://127.0.0.1:8000", "http://127.0.0.1:8001"])
def test_streamlit_chat_posts_to_either_api_port_and_returns_sources(monkeypatch, api_url):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "answer": "A cited answer.",
                "route": "knowledge",
                "sources": [{"source": "SOP-004", "page": 1}],
            }).encode()

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["body"] = json.loads(request.data)
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("KNOWLEDGEHUB_API_URL", api_url)
    result = client.run_rag_agent(
        "repair validation?", "claims_reviewer",
        "customer-1001",
        "session-test",
    )
    assert captured["url"] == api_url + "/chat"
    assert captured["body"] == {
        "question": "repair validation?",
        "role": "claims_reviewer",
        "customer_id": None,
        "session_id": "session-test",
    }
    assert result["answer"] == "A cited answer."
    assert result["sources"][0]["source"] == "SOP-004"


@pytest.mark.parametrize(
    ("persona", "groups"),
    [
        ("customer", ["shared"]),
        ("claims_officer", ["shared", "claims_officer"]),
        ("claims_reviewer", ["shared", "claims_officer", "claims_reviewer"]),
        ("hr_manager", []),
        ("auditor", []),
    ],
)
def test_only_three_personas_have_access_groups(persona, groups):
    assert app.allowed_groups_for_user(persona) == groups


def test_paused_review_reads_top_level_langgraph_state():
    report = {"claim_id": "CLM-1007"}
    request = {"review_id": 123}

    result = {
        "__interrupt__": [{"value": {"review_id": 123}}],
        "report": report,
        "review_request": request,
    }

    assert review._paused_review_fields(result) == (report, request)


def test_paused_review_supports_nested_state_shape():
    report = {"claim_id": "CLM-1007"}
    request = {"review_id": 123}

    assert review._paused_review_fields({
        "__interrupt__": [{}],
        "state": {"report": report, "review_request": request},
    }) == (report, request)
