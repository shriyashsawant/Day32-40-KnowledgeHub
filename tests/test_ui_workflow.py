from fastapi.testclient import TestClient

from knowledge_hub.api import api, cases
from knowledge_hub.claims import assessment_graph as assessment
from frontend.ui import review
from conftest import logged_in_app


def test_pages_and_review(monkeypatch):
    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    client = TestClient(api.app)
    officer_token = client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    reviewer_token = client.post("/auth/login", json={"username": "reviewer", "password": "reviewer"}).json()["access_token"]

    def post(path, data):
        token = reviewer_token if path.startswith("/reviews/") else officer_token
        response = client.post(path, json=data, headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(review, "post", post)
    post("/claims/CLM-1001/preliminary-assessment", {})
    app = logged_in_app("claims_reviewer")
    assert not app.exception
    for page in ["History", "Review"]:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception
        assert not app.error, [item.value for item in app.error]
    app.sidebar.radio[0].set_value("Review").run()

    app.main.button[0].click().run()
    assert any("Suggested action" in item.value and "inspection" in item.value for item in app.main.info)
    pending = app.session_state["pending_review"]
    another = post("/claims/CLM-1001/preliminary-assessment", {})
    assert another["review_request"]["review_id"] == pending["review_request"]["review_id"]
    app.main.selectbox[1].select("override").run()
    app.main.text_area[0].set_value("Require inspection before progression.")
    app.main.text_input[0].set_value("Await inspection")
    app.main.button[-1].click().run()
    assert not app.exception
    assert "CLM-1001" not in client.get(
        "/reviews/pending", headers={"Authorization": f"Bearer {reviewer_token}"}
    ).json()["reviews"]

    app.sidebar.radio[0].set_value("History").run()
    app.main.selectbox[0].select("CLM-1001").run()
    app.main.button[0].click().run()
    history_text = " ".join(item.value for item in app.main.markdown)
    assert "Require inspection before progression." in history_text
    assert "Assessment summary" in history_text

    replay = client.post(
        f"/reviews/{pending['review_request']['review_id']}/decision",
        json={
            "execution_id": another["execution_id"],
            "reviewer_id": "reviewer",
            "decision": "approve",
            "reason": "Second decision attempt.",
        },
        headers={"Authorization": f"Bearer {reviewer_token}"},
    )
    assert replay.status_code == 409
    history = client.get("/cases/CLM-1001/audit", headers={"Authorization": f"Bearer {reviewer_token}"}).json()
    assert len(history["reviews"][0]["decisions"]) == 1
    assert history["reviews"][0]["decisions"][0]["new_status"] == "overridden_for_progression"


def test_officer_can_trace_request_to_claim(monkeypatch):
    from frontend.ui import client
    from knowledge_hub.data.reviews import pending_reviews
    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    api_client = TestClient(api.app)
    officer_token = api_client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    reviewer_token = api_client.post("/auth/login", json={"username": "reviewer", "password": "reviewer"}).json()["access_token"]

    def post(path, data):
        token = reviewer_token if path.startswith("/reviews/") else officer_token
        response = api_client.post(path, json=data, headers={"Authorization": f"Bearer {token}"})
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
    app = logged_in_app("claims_officer")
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
    assert any("Checked policy and photos." in item.value for item in app.main.markdown)
    review_id = pending_reviews()[claim_id]
    assert "awaiting reviewer" in app.main.info[0].value

    reviewer = logged_in_app("claims_reviewer")
    reviewer.sidebar.radio[0].set_value("Review").run()
    assert reviewer.main.selectbox[0].value == claim_id
    reviewer.main.button[0].click().run()
    assert reviewer.session_state["pending_review"]["review_request"]["review_id"] == review_id
    assert reviewer.main.selectbox[1].value is None
    reviewer.main.selectbox[1].select("approve").run()
    reviewer.main.text_area[0].set_value("Evidence was checked by the officer.")
    reviewer.main.button[-1].click().run()
    assert not reviewer.exception
    assert not reviewer.error
    assert claim_id not in pending_reviews()
    audit = api_client.get(
        f"/cases/{claim_id}/audit", headers={"Authorization": f"Bearer {reviewer_token}"}
    ).json()["reviews"][-1]
    assert audit["review_id"] == review_id
    assert audit["decisions"][0]["decision"] == "approve"


def test_officer_retries_assessment_after_registration_when_api_unavailable(monkeypatch):
    from frontend.ui import client
    from knowledge_hub.data.claim_intake import submit_claim, list_submissions
    from knowledge_hub.data.reviews import pending_reviews

    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    api_client = TestClient(api.app)
    officer_token = api_client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    calls = []

    def post(path, data):
        if path.startswith("/claims/"):
            calls.append(path)
        if path.startswith("/claims/") and len(calls) == 1:
            raise RuntimeError("API unavailable")
        response = api_client.post(path, json=data, headers={"Authorization": f"Bearer {officer_token}"})
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(client, "post", post)
    submit_claim(
        "POLICY-5004", "2026-10-18", "hatchback", "front_bumper", "moderate",
        "Front bumper damaged in a parking collision.", 28000,
        ["policy_schedule", "damage_photos"],
    )
    app = logged_in_app("claims_officer")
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
    from knowledge_hub.data.dashboard import dashboard_records
    from knowledge_hub.data.claim_intake import submit_claim, register_submission

    for owner in ["customer-1001", "customer-1002"]:
        policy_number, vehicle_type = (
            ("POLICY-5004", "hatchback") if owner == "customer-1001"
            else ("POLICY-5010", "sedan")
        )
        submit_claim(
            policy_number, "2026-10-18", vehicle_type, "front_bumper", "moderate",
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
    assert sum(row["Status"] == "Submitted" for row in staff) == 1


def test_dashboard_action_opens_correct_screen():
    app = logged_in_app("customer")
    assert app.main.header[0].value == "My claims"
    app.main.button[0].click().run()
    assert app.main.header[0].value == "File a claim"
    officer = logged_in_app("claims_officer")
    assert officer.main.header[0].value == "Claims overview"
    assert officer.main.dataframe
    officer.main.button[0].click().run()
    assert officer.main.header[0].value == "Pending requests"
    assert not officer.exception


def test_reviewer_sees_only_forwarded_claims(monkeypatch):
    from knowledge_hub.data.dashboard import dashboard_records
    from knowledge_hub.chat.chat_tools import build_tools

    monkeypatch.setattr(cases, "graph", assessment.build_assessment_graph())
    client = TestClient(api.app)
    officer_token = client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    app = logged_in_app("claims_reviewer")
    assert not app.main.dataframe
    app.sidebar.radio[0].set_value("Review").run()
    assert not app.main.selectbox and not app.main.button
    client.post("/claims/CLM-1004/preliminary-assessment", json={},
                headers={"Authorization": f"Bearer {officer_token}"}).raise_for_status()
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


def test_customer_resubmits_same_request_and_cannot_repeat_a_saved_form(monkeypatch):
    from fastapi.testclient import TestClient
    from frontend.ui import client as ui_client
    from knowledge_hub.api.api import app as api_app
    from knowledge_hub.data.claim_intake import list_submissions

    api_client = TestClient(api_app)
    customer_token = api_client.post("/auth/login", json={"username": "customer", "password": "customer"}).json()["access_token"]
    officer_token = api_client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]

    def post(path, payload):
        token = officer_token if path.endswith("/hold") else customer_token
        response = api_client.post(path, json=payload, headers={"Authorization": f"Bearer {token}"})
        response.raise_for_status()
        return response.json()

    monkeypatch.setattr(ui_client, "post", post)

    app = logged_in_app("customer")
    app.sidebar.radio[0].set_value("File a claim").run()
    app.main.text_area[0].set_value("The vehicle was damaged during a parking incident.")
    app.main.button[0].click().run()
    assert not app.exception
    assert not app.main.text_area
    assert app.main.button[0].label == "Start another request"
    original = list_submissions()[0]["id"]

    officer = logged_in_app("claims_officer")
    officer.sidebar.radio[0].set_value("Pending requests").run()
    assert not officer.main.checkbox
    assert officer.main.radio[0].value == "needs_information"
    officer.main.text_area[0].set_value("Please supply missing photos.")
    officer.main.button[0].click().run()
    assert not officer.exception
    assert len(list_submissions("needs_information")) == 1

    customer = logged_in_app("customer")
    customer.sidebar.radio[0].set_value("File a claim").run()
    customer.main.selectbox[0].select(original).run()
    assert customer.main.button[0].label == "Update and resubmit"
    customer.main.button[0].click().run()
    assert not customer.exception
    assert not app.main.text_area
    assert len(list_submissions()) == 1
    assert list_submissions("submitted")[0]["id"] == original


def test_pending_selection_displays_and_updates_only_the_chosen_request(monkeypatch):
    from fastapi.testclient import TestClient
    from frontend.ui import client as ui_client
    from knowledge_hub.api.api import app as api_app
    from knowledge_hub.data.claim_intake import submit_claim, list_submissions

    api_client = TestClient(api_app)
    officer_token = api_client.post("/auth/login", json={"username": "officer", "password": "officer"}).json()["access_token"]
    monkeypatch.setattr(ui_client, "post", lambda path, payload: api_client.post(
        path, json=payload, headers={"Authorization": f"Bearer {officer_token}"}
    ).json())

    def submit(owner, description):
        policy_number = "POLICY-5001" if owner == "customer-1001" else "POLICY-5010"
        return submit_claim(
            policy_number, "2026-10-18", "sedan", "side_mirror", "minor",
            description, 25000, ["damage_photos"], customer_id=owner,
        )["id"]

    first = submit("customer-1001", "Mirror damaged while parking outside.")
    second = submit("customer-1001", "Mirror damaged while parking outside.")
    third = submit("customer-1002", "The mirror broke during a collision.")
    app = logged_in_app("claims_officer")
    app.sidebar.radio[0].set_value("Pending requests").run()
    assert f"SUB-{third:05d}" in app.main.subheader[0].value
    app.main.selectbox[0].select(first).run()
    assert f"SUB-{first:05d}" in app.main.subheader[0].value
    assert f"SUB-{second:05d}" in app.main.info[0].value
    details = " ".join(item.value for item in app.main.markdown)
    assert "customer-1001" in details and "Mirror damaged while parking outside." in details
    assert "during a collision" not in details
    app.main.text_area[0].set_value("Please send the policy schedule.")
    app.main.button[0].click().run()
    assert not app.exception
    assert [row["id"] for row in list_submissions("needs_information")] == [first]
    assert {row["id"] for row in list_submissions("submitted")} == {second, third}


def test_policy_conflict_prompts_review_without_selecting_a_decision(monkeypatch):
    from knowledge_hub.claims import assessment_nodes

    monkeypatch.setattr(assessment_nodes, "policy_advisory", lambda claim: {
        "status": "completed", "match": "conflict", "explanation": "Check the reported incident.",
    })
    graph = assessment.build_assessment_graph()
    result = graph.invoke(
        {"claim_id": "CLM-1004", "execution_id": "check-wording"},
        {"configurable": {"thread_id": "check-wording"}},
    )
    monkeypatch.setattr(review, "post", lambda path, data: {**result, "paused_for_review": True})
    app = logged_in_app("claims_reviewer")
    app.sidebar.radio[0].set_value("Review").run()
    app.main.button[0].click().run()
    assert not app.exception
    assert any("possible conflict" in item.value for item in app.main.warning)
    assert any("Review policy conflict" in item.value for item in app.main.markdown)
    assert app.main.selectbox[1].value is None
    assert app.main.button[-1].disabled
