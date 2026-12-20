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
