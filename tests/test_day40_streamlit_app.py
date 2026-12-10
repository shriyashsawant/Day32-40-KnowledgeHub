"""Checks that the Streamlit chat delegates turns to FastAPI."""

import json

from scripts import day40_streamlit_app as app


def test_streamlit_chat_posts_to_api_and_returns_sources(monkeypatch):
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

    monkeypatch.setattr(app.urllib.request, "urlopen", fake_urlopen)
    result = app.run_rag_agent("repair validation?", "reviewer", ["shared", "claims_reviewer"])
    assert captured["url"].endswith("/chat")
    assert captured["body"] == {"question": "repair validation?", "role": "claims_reviewer"}
    assert result["answer"] == "A cited answer."
    assert result["sources"][0]["source"] == "SOP-004"
