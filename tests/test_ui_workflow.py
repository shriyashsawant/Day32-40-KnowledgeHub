"""Exercise each page and drive a review through the real FastAPI handlers."""

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from knowledge_hub.api import api, cases
from knowledge_hub.claims import assessment_graph as assessment
from frontend.ui import review


def test_pages_and_review(monkeypatch):
    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    client = TestClient(api.app)

    def post(path, data):
        response = client.post(path, json=data)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(review, "post", post)
    post("/claims/CLM-1001/preliminary-assessment", {})
    app = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    assert not app.exception
    for role, pages in [
        ("customer", ["File a claim"]),
        ("claims_officer", ["Pending requests", "Claim records"]),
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


def test_officer_can_trace_request_to_claim(monkeypatch):
    from frontend.ui import client
    from knowledge_hub.data.reviews import pending_reviews
    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    api_client = TestClient(api.app)

    def post(path, data):
        response = api_client.post(path, json=data)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(client, "post", post)
    monkeypatch.setattr(review, "post", post)
    from knowledge_hub.data.claim_intake import submit_claim, list_submissions

    request = submit_claim(
        "POLICY-5004", "2026-10-18", "hatchback", "front_bumper", "moderate",
        "Front bumper damaged in a parking collision.", 28000,
        ["policy_schedule", "damage_photos"],
    )
    request_id = f"SUB-{request['id']:05d}"
    app = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    app.sidebar.selectbox[0].select("claims_officer").run()
    app.sidebar.radio[0].set_value("Pending requests").run()
    app.main.text_area[0].set_value("Checked policy and photos.")
    app.main.checkbox[0].check()
    app.main.button[0].click().run()
    assert not app.exception
    claim_id = list_submissions("registered")[0]["claim_id"]
    assert request_id in app.success[0].value and claim_id in app.success[0].value
    assert not app.main.selectbox
    app.sidebar.radio[0].set_value("Claim records").run()
    assert app.main.selectbox[0].value == claim_id
    assert any(request_id in caption.value for caption in app.main.caption)
    review_id = pending_reviews()[claim_id]
    assert "awaiting reviewer" in app.main.info[0].value

    # A different browser can open the original report and record the decision.
    reviewer = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    reviewer.sidebar.selectbox[0].select("claims_reviewer").run()
    reviewer.sidebar.radio[0].set_value("Review").run()
    assert reviewer.main.selectbox[0].value == claim_id
    reviewer.main.button[0].click().run()
    assert reviewer.session_state["pending_review"]["review_request"]["review_id"] == review_id
    reviewer.main.text_area[0].set_value("Evidence was checked by the officer.")
    reviewer.main.button[-1].click().run()
    assert not reviewer.exception
    assert not reviewer.error
    assert claim_id not in pending_reviews()
    assert reviewer.session_state["last_decision"]["review_id"] == review_id


def test_officer_retries_assessment_after_registration_when_api_unavailable(monkeypatch):
    from frontend.ui import client
    from knowledge_hub.data.claim_intake import submit_claim, list_submissions
    from knowledge_hub.data.reviews import pending_reviews

    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    api_client = TestClient(api.app)
    calls = []

    def post(path, data):
        calls.append(path)
        if len(calls) == 1:
            raise RuntimeError("API unavailable")
        response = api_client.post(path, json=data)
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(client, "post", post)
    submit_claim(
        "POLICY-5004", "2026-10-18", "hatchback", "front_bumper", "moderate",
        "Front bumper damaged in a parking collision.", 28000,
        ["policy_schedule", "damage_photos"],
    )
    app = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    app.sidebar.selectbox[0].select("claims_officer").run()
    app.sidebar.radio[0].set_value("Pending requests").run()
    app.main.text_area[0].set_value("Checked evidence.")
    app.main.checkbox[0].check()
    app.main.button[0].click().run()
    assert "API unavailable" in app.warning[0].value
    claim_id = list_submissions("registered")[0]["claim_id"]
    app.sidebar.radio[0].set_value("Claim records").run()
    app.main.button[0].click().run()
    assert not app.exception
    assert calls == [f"/claims/{claim_id}/preliminary-assessment"] * 2
    assert len(list_submissions("registered")) == 1
    assert claim_id in pending_reviews()
    assert app.main.selectbox[0].value == claim_id
    assert not app.main.button


def test_overview_keeps_submissions_scoped_and_counts_registered_claim_once():
    from frontend.ui.dashboard import dashboard_records
    from knowledge_hub.data.claim_intake import submit_claim, register_submission

    for owner in ["customer-1001", "customer-1002", "unassigned"]:
        submit_claim(
            "POLICY-5004", "2026-10-18", "hatchback", "front_bumper", "moderate",
            "A bumper was damaged outside the house.", 28000,
            ["policy_schedule", "damage_photos"], customer_id=owner,
        )
    first = dashboard_records("customer", "customer-1001")
    assert len(first) == 1 and first[0]["Status"] == "Submitted"
    assert dashboard_records("customer", "") == []
    request_id = int(first[0]["Request"].split("-")[1])
    claim = register_submission(request_id, "Evidence checked.")
    records = dashboard_records("customer", "customer-1001")
    assert len(records) == 1
    assert records[0]["Claim"] == claim["claim_id"]
    assert records[0]["Request"] == first[0]["Request"]
    staff = dashboard_records("claims_officer", "")
    assert sum(row["Claim"] == claim["claim_id"] for row in staff) == 1
    assert sum(row["Status"] == "Submitted" for row in staff) == 2


def test_dashboard_action_opens_correct_screen():
    app = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    assert app.main.header[0].value == "My claims"
    app.main.button[0].click().run()
    assert app.main.header[0].value == "File a claim"
    app.sidebar.selectbox[0].select("claims_officer").run()
    assert app.main.header[0].value == "Claims overview"
    assert app.main.dataframe
    app.main.button[0].click().run()
    assert app.main.header[0].value == "Pending requests"
    assert not app.exception


def test_reviewer_sees_only_forwarded_claims(monkeypatch):
    from frontend.ui.dashboard import dashboard_records
    from knowledge_hub.chat.chat_tools import build_tools

    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    client = TestClient(api.app)
    app = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    app.sidebar.selectbox[0].select("claims_reviewer").run()
    assert not app.main.dataframe
    app.sidebar.radio[0].set_value("Review").run()
    assert not app.main.selectbox and not app.main.button
    client.post("/claims/CLM-1004/preliminary-assessment", json={}).raise_for_status()
    app.run()
    assert not app.exception
    assert app.main.selectbox[0].options == ["CLM-1004"]
    assert [r["Claim"] for r in dashboard_records("claims_reviewer", "")] == ["CLM-1004"]
    tools = {t.name: t for t in build_tools("claims_reviewer", None)}
    assert [c["claim_id"] for c in tools["lookup_claims"].invoke({"list_all": True})["claims"]] == ["CLM-1004"]
    for name in ("lookup_claims", "estimate_repair_cost", "check_claim_coverage"):
        assert not tools[name].invoke({"claim_id": "CLM-1001"})["ok"]
    app.sidebar.radio[0].set_value("History").run()
    assert app.main.selectbox[0].options == ["CLM-1004"]


def test_customer_resubmits_same_request_and_cannot_repeat_a_saved_form():
    from knowledge_hub.data.claim_intake import list_submissions

    app = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    app.sidebar.radio[0].set_value("File a claim").run()
    app.main.text_area[0].set_value("The vehicle was damaged during a parking incident.")
    app.main.button[0].click().run()
    assert not app.exception
    assert not app.main.text_area
    assert app.main.button[0].label == "Start another request"
    original = list_submissions()[0]["id"]

    app.sidebar.selectbox[0].select("claims_officer").run()
    app.sidebar.radio[0].set_value("Pending requests").run()
    assert not app.main.checkbox
    assert app.main.radio[0].value == "needs_information"
    app.main.text_area[0].set_value("Please supply missing photos.")
    app.main.button[0].click().run()
    assert not app.exception
    assert len(list_submissions("needs_information")) == 1

    app.sidebar.selectbox[0].select("customer").run()
    app.sidebar.radio[0].set_value("File a claim").run()
    app.main.selectbox[0].select(original).run()
    assert app.main.button[0].label == "Update and resubmit"
    app.main.button[0].click().run()
    assert not app.exception
    assert not app.main.text_area
    assert len(list_submissions()) == 1
    assert list_submissions("submitted")[0]["id"] == original
