"""Integration tests for POST /api/query/stream.

Tests the SSE endpoint contract (auth, validation, event protocol) using a
mocked QueryRouter so tests never hit real AWS or MCP endpoints.
"""

import re
import pytest
from unittest.mock import MagicMock

from conftest import parse_sse_events
from services.bedrock_service import BedrockServiceError
from services.mcp_service import MCPServiceError
from services.query_router import QueryRouterError
from services.rag_service import RAGServiceError


# ── Fixtures ──────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Reset the in-memory rate limiter before each test so tests are independent."""
    from main import limiter
    limiter._storage.reset()
    yield


@pytest.fixture
def mock_streaming_router():
    """A QueryRouter mock whose process_stream() yields a simple SSE sequence."""
    async def _fake_process_stream(query, history):
        yield ("text_delta", {"text": "The answer "})
        yield ("text_delta", {"text": "is 42."})
        yield ("sources", {"sources": []})

    mock = MagicMock()
    mock.process_stream = _fake_process_stream
    return mock


@pytest.fixture
def stream_client(client, mock_streaming_router):
    """TestClient with app.state.query_router replaced by the streaming mock."""
    from main import app

    prior = getattr(app.state, "query_router", None)
    app.state.query_router = mock_streaming_router
    yield client
    app.state.query_router = prior


# ── Tests ─────────────────────────────────────────────────────────


class TestStreamEndpointBasic:

    def test_stream_returns_200_with_sse_content_type(self, stream_client):
        """Successful request returns 200 with text/event-stream content type."""
        with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
            assert r.status_code == 200
            assert "text/event-stream" in r.headers["content-type"]

    def test_stream_emits_text_delta_events(self, stream_client):
        """text_delta events are emitted for each chunk."""
        with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
            events = parse_sse_events(r)

        text_deltas = [e for e in events if e["type"] == "text_delta"]
        assert len(text_deltas) == 2
        assert text_deltas[0]["data"]["text"] == "The answer "
        assert text_deltas[1]["data"]["text"] == "is 42."

    def test_stream_persists_all_text_delta_chunks(self, stream_client):
        """D1: all text_delta chunks are emitted and persistence is confirmed by done.message_saved."""
        with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
            events = parse_sse_events(r)

        # All text_delta chunks are present in the stream
        text_chunks = [e["data"]["text"] for e in events if e["type"] == "text_delta"]
        assert "".join(text_chunks) == "The answer is 42."

        # Persistence is confirmed: message_saved is True in the done event
        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["data"]["message_saved"] is True

    def test_stream_emits_sources_event(self, stream_client):
        """sources event is emitted before done."""
        with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
            events = parse_sse_events(r)

        sources_events = [e for e in events if e["type"] == "sources"]
        assert len(sources_events) == 1
        assert "sources" in sources_events[0]["data"]

    def test_stream_emits_done_with_valid_uuid_conversation_id(self, stream_client):
        """done event contains a valid UUID conversation_id."""
        with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
            events = parse_sse_events(r)

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        conv_id = done_events[0]["data"]["conversation_id"]
        assert re.match(
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
            conv_id,
            re.IGNORECASE,
        ), f"Unexpected conv_id: {conv_id!r}"

    def test_stream_done_message_saved_true(self, stream_client):
        """done event reports message_saved: true when persistence succeeds."""
        with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
            events = parse_sse_events(r)

        done = next(e for e in events if e["type"] == "done")
        assert done["data"]["message_saved"] is True


class TestStreamToolEvents:

    def test_stream_emits_tool_start_and_done_events(self, client):
        """tool_start and tool_done events are emitted during a tool-use turn."""
        async def _with_tools(query, history):
            yield ("tool_start", {"tool": "get_all_patients", "tool_use_id": "toolu_01", "iteration": 1})
            yield ("tool_done", {"tool": "get_all_patients", "tool_use_id": "toolu_01", "elapsed_ms": 12.3, "iteration": 1})
            yield ("text_delta", {"text": "Here are the patients."})
            yield ("sources", {"sources": []})

        from main import app
        mock = MagicMock()
        mock.process_stream = _with_tools
        prior = getattr(app.state, "query_router", None)
        app.state.query_router = mock
        try:
            with client.stream("POST", "/api/query/stream", json={"query": "list patients"}) as r:
                events = parse_sse_events(r)
        finally:
            app.state.query_router = prior

        types = [e["type"] for e in events]
        assert "tool_start" in types
        assert "tool_done" in types

        start_idx = types.index("tool_start")
        done_idx = types.index("tool_done")
        assert start_idx < done_idx


class TestStreamErrorHandling:

    def test_stream_emits_error_event_on_bedrock_failure(self, client):
        """BedrockServiceError mid-stream yields an error SSE event."""
        async def _fail(query, history):
            yield ("text_delta", {"text": "Starting..."})
            raise BedrockServiceError("Throttled")

        from main import app
        mock = MagicMock()
        mock.process_stream = _fail
        prior = getattr(app.state, "query_router", None)
        app.state.query_router = mock
        try:
            with client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                assert r.status_code == 200
                events = parse_sse_events(r)
        finally:
            app.state.query_router = prior

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert error_events[0]["data"]["error_class"] == "BedrockServiceError"

    def test_stream_emits_error_event_on_mcp_failure(self, client):
        """MCPServiceError mid-stream yields an error SSE event."""
        async def _fail(query, history):
            raise MCPServiceError("DB down")
            yield  # make it a generator

        from main import app
        mock = MagicMock()
        mock.process_stream = _fail
        prior = getattr(app.state, "query_router", None)
        app.state.query_router = mock
        try:
            with client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)
        finally:
            app.state.query_router = prior

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert error_events[0]["data"]["error_class"] == "MCPServiceError"

    def test_stream_emits_error_event_on_router_failure(self, client):
        """QueryRouterError mid-stream yields an error SSE event."""
        async def _fail(query, history):
            raise QueryRouterError("Max iterations reached")
            yield

        from main import app
        mock = MagicMock()
        mock.process_stream = _fail
        prior = getattr(app.state, "query_router", None)
        app.state.query_router = mock
        try:
            with client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)
        finally:
            app.state.query_router = prior

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert error_events[0]["data"]["error_class"] == "QueryRouterError"

    def test_stream_emits_error_event_on_rag_failure(self, client):
        """RAGServiceError mid-stream yields an error SSE event."""
        async def _fail(query, history):
            raise RAGServiceError("KB unavailable")
            yield

        from main import app
        mock = MagicMock()
        mock.process_stream = _fail
        prior = getattr(app.state, "query_router", None)
        app.state.query_router = mock
        try:
            with client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)
        finally:
            app.state.query_router = prior

        error_events = [e for e in events if e["type"] == "error"]
        assert len(error_events) == 1
        assert error_events[0]["data"]["error_class"] == "RAGServiceError"

    def test_stream_returns_503_before_streaming_when_router_unavailable(self, client):
        """Returns HTTP 503 (not a stream) when query_router is not configured."""
        from main import app

        prior = getattr(app.state, "query_router", None)
        app.state.query_router = None
        try:
            response = client.post("/api/query/stream", json={"query": "test"})
        finally:
            app.state.query_router = prior

        assert response.status_code == 503
        assert "error" in response.json()

    def test_stream_returns_404_before_streaming_on_unknown_conversation(self, client):
        """Returns HTTP 404 when conversation_id does not exist."""
        from main import app

        mock = MagicMock()
        prior = getattr(app.state, "query_router", None)
        app.state.query_router = mock
        try:
            response = client.post(
                "/api/query/stream",
                json={"query": "test", "conversation_id": "00000000-0000-0000-0000-000000000000"},
            )
        finally:
            app.state.query_router = prior

        assert response.status_code == 404


class TestStreamAuth:

    def test_stream_returns_401_without_auth(self, auth_client):
        """Request without a valid JWT returns 401."""
        response = auth_client.post("/api/query/stream", json={"query": "test"})
        assert response.status_code == 401

    def test_stream_returns_401_with_invalid_token(self, auth_client):
        """Request with an invalid Bearer token returns 401."""
        response = auth_client.post(
            "/api/query/stream",
            json={"query": "test"},
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 401


class TestStreamTitleEvent:
    """Tests for the title SSE event emitted on the first exchange."""

    def _swap_title_svc(self, title_svc):
        """Context manager that swaps app.state.title_service and restores it."""
        from main import app

        class _Ctx:
            def __enter__(self_):
                self_.prior = getattr(app.state, "title_service", None)
                app.state.title_service = title_svc
                return self_

            def __exit__(self_, *_):
                app.state.title_service = self_.prior

        return _Ctx()

    def test_title_event_emitted_on_first_exchange(self, stream_client):
        """title event fires between sources and done on the first exchange."""
        mock_title_svc = MagicMock()

        async def _generate(user_msg, assistant_msg):
            return "Patient Medication Review"

        mock_title_svc.generate = _generate

        with self._swap_title_svc(mock_title_svc):
            with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)

        types = [e["type"] for e in events]
        assert "title" in types

        title_event = next(e for e in events if e["type"] == "title")
        assert title_event["data"]["title"] == "Patient Medication Review"
        assert "conversation_id" in title_event["data"]

    def test_title_event_precedes_done(self, stream_client):
        """title event fires before done."""
        mock_title_svc = MagicMock()

        async def _generate(user_msg, assistant_msg):
            return "Some Title"

        mock_title_svc.generate = _generate

        with self._swap_title_svc(mock_title_svc):
            with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)

        types = [e["type"] for e in events]
        assert types.index("title") < types.index("done")

    def test_title_event_not_emitted_when_title_service_is_none(self, stream_client):
        """No title event when title_service is None (unconfigured)."""
        with self._swap_title_svc(None):
            with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)

        assert not any(e["type"] == "title" for e in events)
        assert any(e["type"] == "done" for e in events)

    def test_title_event_not_emitted_when_generate_returns_none(self, stream_client):
        """No title event when TitleService.generate() returns None (both paths empty)."""
        mock_title_svc = MagicMock()

        async def _generate(user_msg, assistant_msg):
            return None

        mock_title_svc.generate = _generate

        with self._swap_title_svc(mock_title_svc):
            with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                events = parse_sse_events(r)

        assert not any(e["type"] == "title" for e in events)
        assert any(e["type"] == "done" for e in events)

    def test_title_event_not_emitted_on_second_exchange(self, stream_client):
        """No title event on a follow-up turn (conversation_id provided)."""
        mock_title_svc = MagicMock()

        async def _generate(user_msg, assistant_msg):
            return "Should Not Appear"

        mock_title_svc.generate = _generate

        with self._swap_title_svc(mock_title_svc):
            # First turn — get conv_id
            with stream_client.stream("POST", "/api/query/stream", json={"query": "First"}) as r:
                events1 = parse_sse_events(r)
            conv_id = next(e for e in events1 if e["type"] == "done")["data"]["conversation_id"]

            # Second turn — must not emit title
            with stream_client.stream(
                "POST", "/api/query/stream",
                json={"query": "Follow-up", "conversation_id": conv_id},
            ) as r:
                events2 = parse_sse_events(r)

        assert not any(e["type"] == "title" for e in events2)
        assert any(e["type"] == "done" for e in events2)

    def test_done_still_fires_when_title_db_write_fails(self, stream_client):
        """done fires and message_saved is True even if the title DB write raises."""
        mock_title_svc = MagicMock()

        async def _generate(user_msg, assistant_msg):
            return "Title That Will Fail"

        mock_title_svc.generate = _generate

        from main import app
        from services.conversation_service import ConversationService

        original_update = ConversationService.update_conversation_title

        async def _failing_update(self, conversation_id, title):
            raise Exception("DB write error")

        ConversationService.update_conversation_title = _failing_update
        try:
            with self._swap_title_svc(mock_title_svc):
                with stream_client.stream("POST", "/api/query/stream", json={"query": "test"}) as r:
                    events = parse_sse_events(r)
        finally:
            ConversationService.update_conversation_title = original_update

        # title event suppressed (DB write failed)
        assert not any(e["type"] == "title" for e in events)
        # done still fires with message_saved True
        done = next(e for e in events if e["type"] == "done")
        assert done["data"]["message_saved"] is True


class TestStreamConversation:

    def test_stream_reuses_existing_conversation(self, stream_client):
        """Providing an existing conversation_id continues the same conversation."""
        # First turn: create a new conversation
        with stream_client.stream("POST", "/api/query/stream", json={"query": "First question"}) as r:
            events = parse_sse_events(r)
        done = next(e for e in events if e["type"] == "done")
        conv_id = done["data"]["conversation_id"]

        # Second turn: reuse the same conversation_id
        with stream_client.stream(
            "POST", "/api/query/stream",
            json={"query": "Follow-up", "conversation_id": conv_id},
        ) as r:
            events2 = parse_sse_events(r)

        done2 = next(e for e in events2 if e["type"] == "done")
        assert done2["data"]["conversation_id"] == conv_id


class TestStreamValidation:

    def test_stream_validates_empty_query_returns_422(self, client):
        """Empty query string returns 422 before streaming starts."""
        response = client.post("/api/query/stream", json={"query": ""})
        assert response.status_code == 422

    def test_stream_validates_missing_query_returns_422(self, client):
        """Missing query field returns 422."""
        response = client.post("/api/query/stream", json={})
        assert response.status_code == 422

    def test_stream_validates_invalid_conversation_id_returns_422(self, client):
        """Malformed conversation_id fails UUID pattern validation; returns 422."""
        response = client.post(
            "/api/query/stream",
            json={"query": "test", "conversation_id": "not-a-valid-uuid"},
        )
        assert response.status_code == 422
