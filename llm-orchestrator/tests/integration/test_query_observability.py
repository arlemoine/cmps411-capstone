"""Integration tests for PR2 request lifecycle telemetry.

These tests exercise the /api/query endpoint with observability toggles enabled/disabled
and assert emitted JSON logs for events and EMF metrics.
"""

import json
import logging
from io import StringIO
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from models import QueryResponse, Source


def _capture_observability_logger() -> tuple[logging.Logger, StringIO]:
    stream = StringIO()
    logger = logging.getLogger("orchestrator.observability")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(logging.StreamHandler(stream))
    return logger, stream


@pytest.fixture
def mock_router() -> MagicMock:
    source = Source(citation="[1]", type="rag", title="Doc", url="")
    router = MagicMock()
    router.process = AsyncMock(
        return_value=QueryResponse(
            conversation_id="",
            response="Telemetry test response [1]",
            sources=[source],
        )
    )
    return router


@pytest.fixture
def enabled_query_client(monkeypatch: pytest.MonkeyPatch, mock_router: MagicMock):
    monkeypatch.setenv("DEV_MODE", "true")
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "true")
    monkeypatch.setenv("OBSERVABILITY_EMF_ENABLED", "true")
    monkeypatch.setenv("OBSERVABILITY_ENV", "test")

    from main import app

    with TestClient(app) as client:
        app.state.query_router = mock_router
        yield client
    app.state.query_router = None


@pytest.fixture
def disabled_query_client(monkeypatch: pytest.MonkeyPatch, mock_router: MagicMock):
    monkeypatch.setenv("DEV_MODE", "true")
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "false")
    monkeypatch.setenv("OBSERVABILITY_EMF_ENABLED", "true")
    monkeypatch.setenv("OBSERVABILITY_ENV", "test")

    from main import app

    with TestClient(app) as client:
        app.state.query_router = mock_router
        yield client
    app.state.query_router = None


def _parse_payloads(stream: StringIO) -> list[dict]:
    payloads: list[dict] = []
    for line in stream.getvalue().splitlines():
        line = line.strip()
        if not line:
            continue
        payloads.append(json.loads(line))
    return payloads


class TestQueryObservability:

    def test_query_emits_lifecycle_event_and_metric_when_enabled(self, enabled_query_client):
        logger, stream = _capture_observability_logger()

        response = enabled_query_client.post(
            "/api/query",
            json={"query": "What is diabetes?"},
            headers={"X-Request-ID": "req-pr2-123"},
        )

        assert response.status_code == 200
        conversation_id = response.json()["conversation_id"]

        payloads = _parse_payloads(stream)
        assert payloads, "Expected observability payloads when enabled"

        started = next(
            p for p in payloads if p.get("event") == "orchestrator.query.request.started"
        )
        completed = next(
            p for p in payloads if p.get("event") == "orchestrator.query.request.completed"
        )
        metric = next(
            p for p in payloads if "orchestrator.query.duration_ms" in p
        )

        assert started["request_id"] == "req-pr2-123"
        assert completed["request_id"] == "req-pr2-123"
        assert completed["conversation_id"] == conversation_id
        assert completed["status"] == "success"

        assert metric["request_id"] == "req-pr2-123"
        assert metric["conversation_id"] == conversation_id
        assert metric["endpoint"] == "/api/query"
        assert metric["status"] == "success"
        assert metric["orchestrator.query.duration_ms"] >= 0
        # Namespace is hardcoded to DEFAULT_METRICS_NAMESPACE
        assert metric["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "HealthcareAI/Orchestrator"

        logger.handlers.clear()

    def test_query_skips_telemetry_when_disabled(self, disabled_query_client):
        logger, stream = _capture_observability_logger()

        response = disabled_query_client.post(
            "/api/query",
            json={"query": "What is diabetes?"},
            headers={"X-Request-ID": "req-pr2-disabled"},
        )

        assert response.status_code == 200
        assert stream.getvalue().strip() == ""

        logger.handlers.clear()

    def test_query_clears_request_context_after_response(self, monkeypatch, enabled_query_client):
        import main

        called = {"count": 0}
        original = main.clear_request_context

        def wrapped() -> None:
            called["count"] += 1
            original()

        monkeypatch.setattr(main, "clear_request_context", wrapped)

        response = enabled_query_client.post(
            "/api/query",
            json={"query": "Context cleanup check"},
            headers={"X-Request-ID": "req-pr2-cleanup"},
        )

        assert response.status_code == 200
        assert called["count"] == 1
