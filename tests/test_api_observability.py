import logging
import re

from fastapi.testclient import TestClient

from knowledge_hub.api.api import app


def test_health_returns_request_id_and_emits_route_timing_log(caplog):
    with caplog.at_level(logging.INFO, logger="knowledge_hub.api.api"):
        response = TestClient(app).get("/health")

    request_id = response.headers.get("X-Request-ID", "")
    assert re.fullmatch(r"[0-9a-f]{12}", request_id)
    assert f"request_id={request_id}" in caplog.text
    assert "method=GET" in caplog.text
    assert "route=/health" in caplog.text
    assert "status=200" in caplog.text
    assert "elapsed_ms=" in caplog.text
