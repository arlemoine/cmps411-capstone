"""Integration tests for POST /api/query.

TDD cycle — the new behaviour tests will fail until main.py is wired up.
The input-validation tests (400, 401) continue to pass throughout.
"""

import re
import pytest
from unittest.mock import AsyncMock, MagicMock

from models import QueryResponse, Source
from services.bedrock_service import BedrockServiceError


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_rag():
    """A RAGService mock whose query() returns a canned successful response."""
    source = Source(
        citation="[1]",
        type="rag",
        description="Diabetes is a chronic metabolic condition.",
        metadata={"uri": "s3://bucket/doc.pdf"},
    )
    mock = MagicMock()
    mock.query = AsyncMock(
        return_value=QueryResponse(
            conversation_id="",  # endpoint fills this in
            response="Diabetes affects blood sugar regulation. [1]",
            sources=[source],
        )
    )
    return mock


@pytest.fixture
def query_client(client, mock_rag):
    """TestClient with app.state.rag_service replaced by a mock.

    Builds on the existing dev-mode 'client' fixture from conftest.py and
    injects a mock RAGService so tests never hit real AWS endpoints.
    """
    from main import app

    app.state.rag_service = mock_rag
    yield client
    app.state.rag_service = None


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

    def test_query_returns_502_when_rag_service_fails(self, query_client, mock_rag):
        """A BedrockServiceError from the RAG service results in HTTP 502."""
        mock_rag.query = AsyncMock(side_effect=BedrockServiceError("Bedrock unavailable"))

        response = query_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 502


# ── Input validation tests (use plain client — no RAG needed) ─────────────────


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
