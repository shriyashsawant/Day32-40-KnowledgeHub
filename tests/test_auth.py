"""Authentication and role authorization checks for the local API."""

from fastapi.testclient import TestClient

from knowledge_hub.api.api import app


def token(client, username, password):
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_demo_accounts_issue_role_bound_tokens():
    client = TestClient(app)
    for username, password, role in [
        ("officer", "officer", "claims_officer"),
        ("reviewer", "reviewer", "claims_reviewer"),
        ("customer", "customer", "customer"),
    ]:
        access_token = token(client, username, password)
        response = client.get("/auth/me", headers={"Authorization": f"Bearer {access_token}"})
        assert response.json() == {"username": username, "role": role}


def test_invalid_password_and_missing_token_are_rejected():
    client = TestClient(app)
    assert client.post("/auth/login", json={"username": "officer", "password": "wrong"}).status_code == 401
    assert client.post("/chat", json={"question": "hello"}).status_code == 401


def test_reviewer_only_can_submit_review_decisions():
    client = TestClient(app)
    officer = token(client, "officer", "officer")
    reviewer = token(client, "reviewer", "reviewer")
    payload = {
        "execution_id": "auth-test",
        "decision": "approve",
        "reviewer_id": "forged-user",
        "reason": "The review is complete.",
    }
    path = "/reviews/12345/decision"
    assert client.post(path, json=payload, headers={"Authorization": f"Bearer {officer}"}).status_code == 403
    assert client.post(path, json=payload, headers={"Authorization": f"Bearer {reviewer}"}).status_code == 404


def test_intake_writes_are_authenticated_and_role_scoped():
    client = TestClient(app)
    officer = token(client, "officer", "officer")
    reviewer = token(client, "reviewer", "reviewer")
    customer = token(client, "customer", "customer")
    submission = {
        "customer_id": "customer-1001",
        "policy_number": "POLICY-5004",
        "incident_date": "2026-10-18",
        "vehicle_type": "hatchback",
        "damage_type": "front_bumper",
        "severity": "moderate",
        "description": "The front bumper was damaged in a parking collision.",
        "claimed_amount": 28000,
        "evidence_present": ["policy_schedule", "damage_photos"],
    }
    assert client.post("/submissions", json=submission).status_code == 401
    assert client.post("/submissions", json=submission,
                       headers={"Authorization": f"Bearer {officer}"}).status_code == 403
    created = client.post("/submissions", json=submission,
                          headers={"Authorization": f"Bearer {customer}"})
    assert created.status_code == 200
    unrelated_policy = {**submission, "policy_number": "POLICY-5010"}
    assert client.post("/submissions", json=unrelated_policy,
                       headers={"Authorization": f"Bearer {customer}"}).status_code == 422
    submission_id = created.json()["id"]
    path = f"/submissions/{submission_id}/register"
    payload = {"officer_note": "Reviewed the submitted policy and photos."}
    assert client.post(path, json=payload,
                       headers={"Authorization": f"Bearer {reviewer}"}).status_code == 403
    registered = client.post(path, json=payload,
                             headers={"Authorization": f"Bearer {officer}"})
    assert registered.status_code == 200
    assert registered.json()["claim_id"].startswith("CLM-")
    record = client.get(
        f"/claims/{registered.json()['claim_id']}/record",
        headers={"Authorization": f"Bearer {officer}"},
    ).json()
    assert record["intake"]["officer_note"] == payload["officer_note"]


def test_only_customer_role_can_post_customer_timeline_replies():
    client = TestClient(app)
    officer = token(client, "officer", "officer")
    body = {"customer_id": "customer-1001", "review_id": 42, "reply": "Garage: City Auto."}
    response = client.post("/claims/CLM-1001/customer-response", json=body,
                           headers={"Authorization": f"Bearer {officer}"})
    assert response.status_code == 403


def test_api_startup_owns_database_and_seed_setup(monkeypatch):
    from knowledge_hub.api import api as api_module

    calls = []
    monkeypatch.setattr(api_module, "initialize_database", lambda: calls.append("tables"))
    monkeypatch.setattr(api_module, "initialize_data", lambda: calls.append("seed"))
    with TestClient(api_module.app):
        pass
    assert calls == ["tables", "seed"]


def test_read_endpoints_apply_role_checks():
    client = TestClient(app)
    customer = token(client, "customer", "customer")
    officer = token(client, "officer", "officer")
    reviewer = token(client, "reviewer", "reviewer")
    customer_headers = {"Authorization": f"Bearer {customer}"}
    officer_headers = {"Authorization": f"Bearer {officer}"}
    reviewer_headers = {"Authorization": f"Bearer {reviewer}"}

    first_options = client.get("/intake/options", params={"customer_id": "customer-1001"},
                               headers=customer_headers)
    second_options = client.get("/intake/options", params={"customer_id": "customer-1002"},
                                headers=customer_headers)
    assert first_options.status_code == second_options.status_code == 200
    assert first_options.json()["policy_numbers"] == ["POLICY-5001", "POLICY-5004"]
    assert second_options.json()["policy_numbers"] == ["POLICY-5003", "POLICY-5010"]
    assert client.get("/intake/options", headers=customer_headers).status_code == 403
    assert client.get("/intake/options", headers=reviewer_headers).status_code == 403
    assert client.get("/submissions", headers=reviewer_headers).status_code == 403
    assert client.get("/claims/records", headers=officer_headers).status_code == 200
    assert client.get("/claims/records", headers=reviewer_headers).status_code == 403
    assert client.get("/reviews/pending", headers=reviewer_headers).status_code == 200
    assert client.get("/reviews/pending", headers=officer_headers).status_code == 403
    assert client.get("/timeline", params={"submission_id": 1},
                      headers=reviewer_headers).status_code == 403
    assert client.get("/dashboard", params={"customer_id": "customer-1001"},
                      headers=customer_headers).status_code == 200
    assert client.get("/dashboard", params={"customer_id": "customer-9999"},
                      headers=customer_headers).status_code == 403


def test_reviewer_can_only_open_forwarded_claims(monkeypatch):
    from knowledge_hub.api import cases
    from knowledge_hub.claims.assessment_graph import build_assessment_graph

    monkeypatch.setattr(cases, "graph", build_assessment_graph())
    client = TestClient(app)
    reviewer = {"Authorization": "Bearer " + token(client, "reviewer", "reviewer")}
    officer = {"Authorization": "Bearer " + token(client, "officer", "officer")}
    path = "/claims/CLM-1001/preliminary-assessment"
    assert client.post(path, headers=reviewer, json={}).status_code == 403
    assert client.get("/cases/CLM-1001/audit", headers=reviewer).status_code == 404
    started = client.post(path, headers=officer, json={}).json()
    review_id = started["review_request"]["review_id"]
    opened = client.post(path, headers=reviewer, json={"pending_review_id": review_id})
    assert opened.json()["execution_id"] == started["execution_id"]
    decision = client.post(f"/reviews/{review_id}/decision", headers=reviewer, json={
        "execution_id": started["execution_id"], "decision": "approve",
        "reason": "The officer checked the documents.",
    })
    assert decision.json()["reviewer_decision"]["reviewer_id"] == "reviewer"
    assert client.post(path, headers=reviewer, json={"previous_review_id": review_id}).status_code == 403


def test_streamlit_login_history_and_expiry(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from frontend.ui import client
    from knowledge_hub.api import auth
    from knowledge_hub.data.chat_history import save_session

    api = TestClient(app)

    def login(username, password):
        return api.post("/auth/login", json={"username": username, "password": password}).json()

    monkeypatch.setattr(client, "login", login)
    ui = AppTest.from_file("../frontend/app.py", default_timeout=15).run()
    ui.text_input[0].set_value("reviewer")
    ui.text_input[1].set_value("reviewer")
    ui.button[0].click().run()
    save_session("visible-session", "claims_reviewer")
    save_session("other-session", "claims_officer")
    ui.sidebar.radio[0].set_value("History").run()
    assert not ui.error, [item.value for item in ui.error]
    history = " ".join(item.value for item in ui.main.markdown)
    assert "visible-session" in history and "other-session" not in history

    monkeypatch.setattr(auth, "JWT_EXPIRE_MINUTES", -1)
    expired = auth.create_access_token("reviewer", "claims_reviewer")
    assert api.get("/auth/me", headers={"Authorization": "Bearer " + expired}).status_code == 401
    ui.session_state["access_token"] = expired
    ui.run()
    assert not ui.exception and not ui.sidebar.radio
    assert ui.button[0].label == "Sign in"
    assert "session_id" not in ui.session_state
