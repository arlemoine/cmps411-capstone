"""Integration tests for PR2 request lifecycle telemetry.

These tests exercise the /api/query endpoint with OBS_LOG_TARGET values and
assert emitted JSON logs for events and metric payloads.
"""

import json
import logging
from io import StringIO
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from models import QueryResponse, Source
from services.bedrock_service import BedrockServiceError
from services.mcp_service import MCPServiceError
from services.query_router import QueryRouterError
from services.rag_service import RAGServiceError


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
    monkeypatch.setenv("OBS_LOG_TARGET", "local")
    monkeypatch.setenv("OBSERVABILITY_ENV", "test")

    from main import app

    with TestClient(app) as client:
        app.state.query_router = mock_router
        yield client
    app.state.query_router = None


@pytest.fixture
def disabled_query_client(monkeypatch: pytest.MonkeyPatch, mock_router: MagicMock):
    monkeypatch.setenv("DEV_MODE", "true")
    monkeypatch.setenv("OBS_LOG_TARGET", "off")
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


def _assert_query_error_telemetry(
    payloads: list[dict],
    *,
    request_id: str,
    conversation_id: str,
    error_class: str,
    status_code: int = 502,
    metric_error_class: str | None = None,
) -> None:
    completed = next(
        p for p in payloads if p.get("event") == "orchestrator.query.request.completed"
    )
    metric = next(
        p for p in payloads if "orchestrator.query.duration_ms" in p
    )

    assert completed["request_id"] == request_id
    assert completed["conversation_id"] == conversation_id
    assert completed["stage"] == "query.request"
    assert completed["status"] == "error"
    assert completed["status_code"] == status_code
    assert completed["duration_ms"] >= 0
    assert completed["error_class"] == error_class

    assert metric["request_id"] == request_id
    assert metric["conversation_id"] == conversation_id
    assert metric["stage"] == "query.request"
    assert metric["status"] == "error"
    assert metric["error_class"] == (metric_error_class or error_class)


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
        assert started["stage"] == "query.request"
        assert started["endpoint"] == "/api/query"
        assert started["status"] == "started"
        assert completed["request_id"] == "req-pr2-123"
        assert completed["conversation_id"] == conversation_id
        assert completed["stage"] == "query.request"
        assert completed["status"] == "success"
        assert completed["status_code"] == 200
        assert completed["duration_ms"] >= 0

        assert metric["request_id"] == "req-pr2-123"
        assert metric["conversation_id"] == conversation_id
        assert metric["stage"] == "query.request"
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

    @pytest.mark.parametrize(
        "error_factory,expected_error_class",
        [
            (lambda: BedrockServiceError("bedrock unavailable"), "BedrockServiceError"),
            (lambda: RAGServiceError("kb unavailable"), "RAGServiceError"),
            (lambda: MCPServiceError("mcp unavailable"), "MCPServiceError"),
            (lambda: QueryRouterError("router failed"), "QueryRouterError"),
        ],
    )
    def test_query_error_emits_completed_event_with_stage_and_error_class(
        self,
        enabled_query_client,
        mock_router,
        error_factory,
        expected_error_class,
    ):
        logger, stream = _capture_observability_logger()
        request_id = f"req-pr5-error-{expected_error_class.lower()}"
        mock_router.process = AsyncMock(side_effect=error_factory())

        response = enabled_query_client.post(
            "/api/query",
            json={"query": "What is diabetes?"},
            headers={"X-Request-ID": request_id},
        )

        assert response.status_code == 502
        conversation_id = response.json()["conversation_id"]

        payloads = _parse_payloads(stream)
        _assert_query_error_telemetry(
            payloads,
            request_id=request_id,
            conversation_id=conversation_id,
            error_class=expected_error_class,
        )

        logger.handlers.clear()

    def test_query_unexpected_error_buckets_metric_error_class(self, enabled_query_client, mock_router):
        logger, stream = _capture_observability_logger()
        request_id = "req-pr5-error-runtimeerror"
        mock_router.process = AsyncMock(side_effect=RuntimeError("boom"))

        response = enabled_query_client.post(
            "/api/query",
            json={"query": "What is diabetes?"},
            headers={"X-Request-ID": request_id},
        )

        assert response.status_code == 500
        conversation_id = response.json()["conversation_id"]

        payloads = _parse_payloads(stream)
        _assert_query_error_telemetry(
            payloads,
            request_id=request_id,
            conversation_id=conversation_id,
            error_class="RuntimeError",
            status_code=500,
            metric_error_class="UnhandledException",
        )

        logger.handlers.clear()
