"""Exercise each page and drive a review through the real FastAPI handlers."""

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from knowledge_hub.api import api
from knowledge_hub.claims import assessment
from knowledge_hub.ui import review


def test_pages_and_review(monkeypatch):
    monkeypatch.setattr(api, "graph", assessment.build_assessment_graph())
    monkeypatch.setattr(assessment, "search_claim_documents", lambda *args: [])
    client = TestClient(api.app)

    def post(path, data):
        response = client.post(path, json=data)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(review, "post", post)
    app = AppTest.from_file("../scripts/streamlit_app.py", default_timeout=15).run()
    assert not app.exception
    for role, pages in [
        ("customer", ["File a claim"]),
        ("claims_officer", ["Claims", "Claim intake"]),
        ("claims_reviewer", ["History", "Review"]),
    ]:
        app.sidebar.selectbox[0].select(role).run()
        for page in pages:
            app.sidebar.radio[0].set_value(page).run()
            assert not app.exception
            assert not app.error

    app.main.button[0].click().run()
    pending = app.session_state["pending_review"]
    another = post("/claims/CLM-1001/preliminary-assessment", {})
    assert another["review_request"]["review_id"] == pending["review_request"]["review_id"]
    app.main.selectbox[1].select("override").run()
    app.main.text_area[0].set_value("Require inspection before progression.")
    app.main.text_input[1].set_value("Await inspection")
    app.main.button[-1].click().run()
    assert not app.exception
    assert app.session_state["last_decision"]["status"] == "overridden_for_progression"

    replay = client.post(
        f"/reviews/{pending['review_request']['review_id']}/decision",
        json={
            "execution_id": another["execution_id"],
            "reviewer_id": "reviewer",
            "decision": "approve",
            "reason": "Second decision attempt.",
        },
    )
    assert replay.status_code == 409
    history = client.get("/cases/CLM-1001/audit").json()
    assert len(history["reviews"][0]["decisions"]) == 1
