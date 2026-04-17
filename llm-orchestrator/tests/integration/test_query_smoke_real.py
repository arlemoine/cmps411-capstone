"""Real-Bedrock smoke tests for POST /api/query and POST /api/query/stream.

These tests hit the real Bedrock API and real MCP/RAG services. They exist to
catch bugs that only manifest against real infrastructure — for example, a
streaming event-parsing bug that returns empty text despite a successful API call.

Skipped when BEDROCK_MODEL_ID is not set (i.e. outside the Docker stack).

Run with:
    docker exec capstone-orchestrator python -m pytest \
        tests/integration/test_query_smoke_real.py -v -s
"""

import os
import re

import pytest

from conftest import parse_sse_events as _parse_sse_events

pytestmark = pytest.mark.skipif(
    not os.getenv("BEDROCK_MODEL_ID"),
    reason="BEDROCK_MODEL_ID not set — skipping real-Bedrock smoke tests",
)

_SIMPLE_QUERY = "Introduce yourself in one sentence."


def _mcp_is_healthy() -> bool:
    """Check if the MCP server is reachable and healthy inside the Docker network."""
    try:
        import httpx
        r = httpx.get("http://mcp-server:8000/health", timeout=3.0)
        return r.status_code == 200 and r.json().get("database") == "connected"
    except Exception:
        return False


# ── Non-streaming ──────────────────────────────────────────────────


class TestNonStreamingResponseContent:
    """Verify POST /api/query returns real, non-empty response text."""

    def test_non_streaming_response_text_is_non_empty(self, client):
        """The response field must contain a non-empty string.

        This is the minimum correctness bar. If this fails, the endpoint is
        broken at a fundamental level — e.g. a streaming event-parsing bug
        that silently drops all text tokens.
        """
        r = client.post("/api/query", json={"query": _SIMPLE_QUERY})
        assert r.status_code == 200, f"Expected 200, got {r.status_code}: {r.text[:200]}"
        body = r.json()
        assert "response" in body
        assert isinstance(body["response"], str)
        assert len(body["response"]) > 10, (
            f"Response text is suspiciously short: {body['response']!r}"
        )

    def test_non_streaming_conversation_id_is_valid_uuid(self, client):
        """conversation_id in the response must be a valid UUID."""
        r = client.post("/api/query", json={"query": _SIMPLE_QUERY})
        assert r.status_code == 200
        conv_id = r.json().get("conversation_id", "")
        assert re.match(
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
            conv_id,
            re.IGNORECASE,
        ), f"Invalid conversation_id: {conv_id!r}"

    def test_non_streaming_sources_field_is_list(self, client):
        """sources must be a list (may be empty for a no-tool query)."""
        r = client.post("/api/query", json={"query": _SIMPLE_QUERY})
        assert r.status_code == 200
        assert isinstance(r.json().get("sources"), list)


# ── Streaming ─────────────────────────────────────────────────────


class TestStreamingResponseContent:
    """Verify POST /api/query/stream emits real text_delta events with content.

    These are the tests that would have caught the contentBlockStart bug:
    the streaming endpoint appeared to work (200, SSE format valid, done event
    received) but text_delta events were never emitted.
    """

    def test_streaming_emits_at_least_one_text_delta_event(self, client):
        """At least one text_delta event must be emitted.

        The streaming endpoint appearing to work (200, done event) is not
        sufficient — this test ensures the model actually produced tokens.
        """
        with client.stream("POST", "/api/query/stream", json={"query": _SIMPLE_QUERY}) as r:
            assert r.status_code == 200
            events = _parse_sse_events(r)

        text_deltas = [e for e in events if e["type"] == "text_delta"]
        assert len(text_deltas) >= 1, (
            "No text_delta events were emitted. The streaming path may have a "
            "token-dropping bug (e.g. missing contentBlockStart handling)."
        )

    def test_streaming_text_delta_chunks_form_non_empty_response(self, client):
        """The concatenated text_delta chunks must form a substantive response.

        Guards against bugs where text_delta events are emitted but contain
        only whitespace or trivially short content.
        """
        with client.stream("POST", "/api/query/stream", json={"query": _SIMPLE_QUERY}) as r:
            events = _parse_sse_events(r)

        full_text = "".join(
            e["data"]["text"] for e in events
            if e["type"] == "text_delta" and "text" in e.get("data", {})
        )
        assert len(full_text) > 20, (
            f"Concatenated text_delta output is too short: {full_text!r}"
        )

    def test_streaming_done_event_confirms_persistence(self, client):
        """done event must have message_saved: true when response text exists."""
        with client.stream("POST", "/api/query/stream", json={"query": _SIMPLE_QUERY}) as r:
            events = _parse_sse_events(r)

        done_events = [e for e in events if e["type"] == "done"]
        assert len(done_events) == 1
        assert done_events[0]["data"].get("message_saved") is True

    def test_streaming_and_non_streaming_both_return_non_empty_text(self, client):
        """Both endpoints must return non-empty text for the same query.

        Proves parity — a bug that only affects one path will fail here.
        """
        query = _SIMPLE_QUERY

        # Non-streaming
        r_ns = client.post("/api/query", json={"query": query})
        assert r_ns.status_code == 200
        ns_text = r_ns.json().get("response", "")
        assert len(ns_text) > 10, f"Non-streaming response empty: {ns_text!r}"

        # Streaming
        with client.stream("POST", "/api/query/stream", json={"query": query}) as r_s:
            events = _parse_sse_events(r_s)
        s_text = "".join(
            e["data"]["text"] for e in events
            if e["type"] == "text_delta" and "text" in e.get("data", {})
        )
        assert len(s_text) > 10, f"Streaming response empty: {s_text!r}"


# ── MCP path ──────────────────────────────────────────────────────


@pytest.mark.skipif(not _mcp_is_healthy(), reason="MCP server not healthy or database disconnected")
class TestStreamingMCPPath:
    """Verify streaming endpoint works end-to-end through an MCP tool call."""

    def test_mcp_query_returns_non_empty_text_and_mcp_sources(self, client):
        """A query that triggers an MCP tool must produce text and mcp-type sources."""
        query = "Which veterans have been exposed to burn pits and have a respiratory diagnosis?"
        with client.stream("POST", "/api/query/stream", json={"query": query}) as r:
            assert r.status_code == 200
            events = _parse_sse_events(r)

        full_text = "".join(
            e["data"]["text"] for e in events
            if e["type"] == "text_delta" and "text" in e.get("data", {})
        )
        assert len(full_text) > 20, f"MCP query produced empty text: {full_text!r}"

        sources_events = [e for e in events if e["type"] == "sources"]
        assert len(sources_events) == 1
        all_sources = sources_events[0]["data"].get("sources", [])
        mcp_sources = [s for s in all_sources if s.get("type") == "mcp"]
        assert len(mcp_sources) >= 1, (
            f"Expected at least one mcp source, got: {all_sources}"
        )
