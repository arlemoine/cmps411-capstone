"""Integration tests for POST /api/query.

Tests the endpoint contract (auth, validation, response schema) using a mocked
QueryRouter so tests never hit real AWS or MCP server endpoints.
"""

import re
import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient

from models import QueryResponse, Source
from services.bedrock_service import BedrockServiceError
from services.mcp_service import MCPServiceError
from services.query_router import QueryRouterError


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_router():
    """A QueryRouter mock whose process() returns a canned successful response."""
    source = Source(
        citation="[1]",
        type="rag",
        title="Doc",
        url="",
    )
    mock = MagicMock()
    mock.process = AsyncMock(
        return_value=QueryResponse(
            conversation_id="",  # endpoint fills this in
            response="Diabetes affects blood sugar regulation. [1]",
            sources=[source],
        )
    )
    return mock


@pytest.fixture
def query_client(client, mock_router):
    """TestClient with app.state.query_router replaced by a mock.

    Builds on the existing dev-mode 'client' fixture from conftest.py and
    injects a mock QueryRouter so tests never hit real AWS or MCP endpoints.
    """
    from main import app

    app.state.query_router = mock_router
    yield client
    app.state.query_router = None


# ── Behaviour tests (require query_client) ────────────────────────────────────


class TestQueryEndpointBehaviour:

    def test_query_returns_200(self, query_client):
        """A valid query returns HTTP 200."""
        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 200

    def test_query_response_schema(self, query_client):
        """The 200 response contains conversation_id, response, and sources."""
        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        body = response.json()
        assert "conversation_id" in body
        assert "response" in body
        assert "sources" in body

    def test_query_returns_valid_conversation_id(self, query_client):
        """The returned conversation_id matches the conv_<12 hex> format."""
        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        conv_id = response.json()["conversation_id"]
        assert re.match(r"^conv_[a-z0-9]{12}$", conv_id), f"Unexpected conv_id: {conv_id!r}"

    def test_query_response_has_sources_list(self, query_client):
        """The sources field is a list (may be empty)."""
        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        assert isinstance(response.json()["sources"], list)

    def test_query_creates_new_conversation_when_none_provided(self, query_client):
        """Omitting conversation_id generates a fresh conversation."""
        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 200
        assert response.json()["conversation_id"].startswith("conv_")

    def test_query_continues_existing_conversation(self, query_client):
        """Providing an existing conversation_id returns the same id."""
        first = query_client.post("/api/query", json={"query": "What is diabetes?"})
        conv_id = first.json()["conversation_id"]

        second = query_client.post(
            "/api/query",
            json={"query": "Tell me more.", "conversation_id": conv_id},
        )
        assert second.status_code == 200
        assert second.json()["conversation_id"] == conv_id

    def test_query_returns_502_on_bedrock_error(self, query_client, mock_router):
        """A BedrockServiceError from the router results in HTTP 502 with conversation_id."""
        mock_router.process = AsyncMock(side_effect=BedrockServiceError("Bedrock unavailable"))

        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 502
        body = response.json()
        assert "error" in body
        assert "conversation_id" in body
        assert body["conversation_id"].startswith("conv_")

    def test_query_returns_502_on_mcp_error(self, query_client, mock_router):
        """An MCPServiceError from the router results in HTTP 502 with conversation_id."""
        mock_router.process = AsyncMock(side_effect=MCPServiceError("MCP unavailable"))

        response = query_client.post("/api/query", json={"query": "Find patients"})
        assert response.status_code == 502
        body = response.json()
        assert "error" in body
        assert "conversation_id" in body
        assert body["conversation_id"].startswith("conv_")

    def test_query_returns_502_on_router_error(self, query_client, mock_router):
        """A QueryRouterError from the router results in HTTP 502 with conversation_id."""
        mock_router.process = AsyncMock(side_effect=QueryRouterError("Max iterations"))

        response = query_client.post("/api/query", json={"query": "Problematic query"})
        assert response.status_code == 502
        body = response.json()
        assert "error" in body
        assert "conversation_id" in body
        assert body["conversation_id"].startswith("conv_")

    def test_query_returns_500_with_conversation_id_on_unexpected_error(self, query_client, mock_router):
        """An unexpected exception returns 500 with conversation_id preserved."""
        mock_router.process = AsyncMock(side_effect=RuntimeError("Something unexpected"))

        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 500
        body = response.json()
        assert "error" in body
        assert "conversation_id" in body
        assert body["conversation_id"].startswith("conv_")


# ── Input validation tests (use plain client — no router needed) ──────────────


class TestQueryEndpointValidation:

    def test_empty_query_returns_400(self, client):
        response = client.post("/api/query", json={"query": ""})
        assert response.status_code == 400

    def test_missing_query_field_returns_400(self, client):
        response = client.post("/api/query", json={})
        assert response.status_code == 400

    def test_invalid_conversation_id_returns_400(self, client):
        response = client.post(
            "/api/query",
            json={"query": "Follow up", "conversation_id": "not_a_valid_id"},
        )
        assert response.status_code == 400

    def test_requires_auth(self, auth_client):
        response = auth_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 401


@pytest.mark.asyncio
class TestGlobalExceptionHandler:
    """Tests for the app-level catch-all exception handler."""

    async def test_global_500_includes_debug_in_dev_mode(self):
        """In DEV_MODE, the global 500 handler includes exception type and message."""
        import os
        os.environ["DEV_MODE"] = "true"
        from main import global_exception_handler

        exc = RuntimeError("test boom")
        response = await global_exception_handler(None, exc)

        assert response.status_code == 500
        import json
        body = json.loads(response.body)
        assert body["error"] == "Internal server error"
        assert body["debug"]["exception_type"] == "RuntimeError"
        assert "test boom" in body["debug"]["exception_message"]

    async def test_global_500_no_debug_without_dev_mode(self):
        """Without DEV_MODE, the global 500 handler omits debug details."""
        import os
        os.environ.pop("DEV_MODE", None)
        from main import global_exception_handler

        exc = ValueError("secret details")
        response = await global_exception_handler(None, exc)

        import json
        body = json.loads(response.body)
        assert body["error"] == "Internal server error"
        assert "debug" not in body

        # Restore DEV_MODE for other tests
        os.environ["DEV_MODE"] = "true"


class TestStartupWiring:

    def test_lifespan_passes_observability_config_to_query_router(self, monkeypatch):
        monkeypatch.setenv("DEV_MODE", "true")
        monkeypatch.setenv("OBS_LOG_TARGET", "local+cloudwatch")
        monkeypatch.setenv("OBSERVABILITY_ENV", "test")
        monkeypatch.setenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6")
        monkeypatch.setenv("BEDROCK_KB_ID", "kb_test_123")
        # Use obvious non-secret test values that avoid common scanner signatures.
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-access-key-id")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret-access-key")

        import main

        captured: dict[str, object] = {}
        fake_bedrock = MagicMock(name="bedrock")
        fake_rag = MagicMock(name="rag")
        fake_mcp = MagicMock(name="mcp")
        fake_mcp.close = AsyncMock()

        class FakeQueryRouter:
            def __init__(self, bedrock, rag, mcp, obs_config):
                captured["bedrock"] = bedrock
                captured["rag"] = rag
                captured["mcp"] = mcp
                captured["obs_config"] = obs_config

        monkeypatch.setattr(
            main,
            "BedrockService",
            lambda region, model_id, obs_config=None: fake_bedrock,
        )
        monkeypatch.setattr(
            main,
            "RAGService",
            lambda region, kb_id, obs_config=None: fake_rag,
        )
        monkeypatch.setattr(
            main,
            "MCPService",
            lambda base_url, obs_config=None: fake_mcp,
        )
        monkeypatch.setattr(main, "QueryRouter", FakeQueryRouter)

        with TestClient(main.app):
            assert captured["bedrock"] is fake_bedrock
            assert captured["rag"] is fake_rag
            assert captured["mcp"] is fake_mcp
            assert captured["obs_config"] is main.app.state.observability_config
            assert main.app.state.observability_config.log_target.value == "local+cloudwatch"
