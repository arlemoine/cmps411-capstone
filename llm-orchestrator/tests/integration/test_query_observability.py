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
    monkeypatch.setenv("OBS_LOG_TARGET", "container")
    monkeypatch.setenv("OBSERVABILITY_ENV", "test")

    from main import app
    from auth import get_current_user, UserPrincipal

    app.dependency_overrides[get_current_user] = lambda: UserPrincipal(sub="obs-test-sub")
    try:
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer fakehdr.eyJzdWIiOiAib2JzLWVuYWJsZWQtc3ViIn0.fakesig"})
            app.state.query_router = mock_router
            yield client
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.state.query_router = None


@pytest.fixture
def disabled_query_client(monkeypatch: pytest.MonkeyPatch, mock_router: MagicMock):
    monkeypatch.setenv("OBS_LOG_TARGET", "off")
    monkeypatch.setenv("OBSERVABILITY_ENV", "test")

    from main import app
    from auth import get_current_user, UserPrincipal

    app.dependency_overrides[get_current_user] = lambda: UserPrincipal(sub="obs-test-sub")
    try:
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer fakehdr.eyJzdWIiOiAib2JzLWRpc2FibGVkLXN1YiJ9.fakesig"})
            app.state.query_router = mock_router
            yield client
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.state.query_router = None


@pytest.fixture
def debug_events_query_client(monkeypatch: pytest.MonkeyPatch, mock_router: MagicMock):
    monkeypatch.setenv("OBS_LOG_TARGET", "container+response")
    monkeypatch.setenv("OBSERVABILITY_ENV", "test")

    from main import app
    from auth import get_current_user, UserPrincipal

    app.dependency_overrides[get_current_user] = lambda: UserPrincipal(sub="obs-test-sub")
    try:
        with TestClient(app) as client:
            client.headers.update({"Authorization": "Bearer fakehdr.eyJzdWIiOiAib2JzLWRlYnVnLXN1YiJ9.fakesig"})
            app.state.query_router = mock_router
            yield client
    finally:
        app.dependency_overrides.pop(get_current_user, None)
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

    def test_query_response_omits_debug_observability_when_gate_disabled(self, enabled_query_client):
        response = enabled_query_client.post(
            "/api/query",
            json={"query": "What is diabetes?"},
            headers={"X-Request-ID": "req-no-debug-field"},
        )

        assert response.status_code == 200
        assert "debug_observability" not in response.json()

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

    def test_query_response_includes_debug_observability_when_enabled(self, debug_events_query_client):
        response = debug_events_query_client.post(
            "/api/query",
            json={"query": "What is diabetes?"},
            headers={"X-Request-ID": "req-debug-success"},
        )

        assert response.status_code == 200
        body = response.json()
        assert "debug_observability" in body
        debug_events = body["debug_observability"]
        assert isinstance(debug_events, list)
        assert len(debug_events) >= 2
        assert any(e.get("event") == "orchestrator.query.request.started" for e in debug_events)
        assert any(e.get("event") == "orchestrator.query.request.completed" for e in debug_events)
        assert all(e.get("request_id") == "req-debug-success" for e in debug_events)

    def test_query_error_response_includes_debug_observability_when_enabled(
        self,
        debug_events_query_client,
        mock_router,
    ):
        mock_router.process = AsyncMock(side_effect=MCPServiceError("mcp unavailable"))

        response = debug_events_query_client.post(
            "/api/query",
            json={"query": "Find patients"},
            headers={"X-Request-ID": "req-debug-error"},
        )

        assert response.status_code == 502
        body = response.json()
        assert "debug_observability" in body
        debug_events = body["debug_observability"]
        assert isinstance(debug_events, list)
        completed = next(e for e in debug_events if e.get("event") == "orchestrator.query.request.completed")
        assert completed["status"] == "error"
        assert completed["error_class"] == "MCPServiceError"

    def test_debug_observability_emits_truncation_marker_when_cap_exceeded(
        self,
        debug_events_query_client,
        mock_router,
    ):
        source = Source(citation="[1]", type="rag", title="Doc", url="")

        async def _many_events_process(_query, _history):
            import main

            for idx in range(main._OBS_DEBUG_EVENT_CAPTURE_LIMIT + 10):
                main.emit_event(
                    f"orchestrator.debug.synthetic.{idx}",
                    fields={"stage": "synthetic", "status": "ok", "index": idx},
                    config=main.app.state.observability_config,
                )
            return QueryResponse(conversation_id="", response="done", sources=[source])

        mock_router.process = AsyncMock(side_effect=_many_events_process)

        response = debug_events_query_client.post(
            "/api/query",
            json={"query": "Generate lots of events"},
            headers={"X-Request-ID": "req-debug-cap"},
        )

        assert response.status_code == 200
        debug_events = response.json()["debug_observability"]
        truncation = next(
            (e for e in debug_events if e.get("event") == "orchestrator.debug.events.truncated"),
            None,
        )
        assert truncation is not None
        assert truncation["captured_event_limit"] == 200
