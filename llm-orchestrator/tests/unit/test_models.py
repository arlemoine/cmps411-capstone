"""Unit tests for Pydantic request/response models."""

import pytest
from pydantic import ValidationError

from models import QueryRequest, Source


# ─────────────────────────────────────────────────────────────────────────────
# QueryRequest
# ─────────────────────────────────────────────────────────────────────────────


class TestQueryRequest:

    def test_valid_query_no_conversation_id(self):
        req = QueryRequest(query="What is diabetes?")
        assert req.query == "What is diabetes?"
        assert req.conversation_id is None

    def test_valid_query_with_conversation_id(self):
        req = QueryRequest(query="Follow up question", conversation_id="conv_abc123xyz012")
        assert req.conversation_id == "conv_abc123xyz012"

    def test_empty_query_raises(self):
        with pytest.raises(ValidationError):
            QueryRequest(query="")

    def test_missing_query_raises(self):
        with pytest.raises(ValidationError):
            QueryRequest()

    def test_invalid_conversation_id_pattern_raises(self):
        """Each of these violates the ^conv_[a-z0-9]{12}$ pattern in a different way."""
        invalid_ids = [
            "CONV_abc123xyz012",    # uppercase prefix
            "conv_ABC123xyz012",    # uppercase hex chars
            "conv_short",           # too short
            "conv_toolongbyalot",   # too long
            "notconv_abc123xyz012", # wrong prefix
            "conv_abc123xyz!@",     # special characters
        ]
        for bad_id in invalid_ids:
            with pytest.raises(ValidationError):
                QueryRequest(query="test", conversation_id=bad_id)


# ─────────────────────────────────────────────────────────────────────────────
# Source
# ─────────────────────────────────────────────────────────────────────────────


class TestSource:

    def test_valid_source(self):
        source = Source(
            citation="[1]",
            type="rag",
            description="Clinical guidelines document",
            metadata={"document_id": "doc_123"},
        )
        assert source.citation == "[1]"
        assert source.type == "rag"

    def test_valid_mcp_source(self):
        source = Source(
            citation="[2]",
            type="mcp",
            description="Patient record lookup",
            metadata={"tool": "get_patient_labs"},
        )
        assert source.type == "mcp"

    def test_invalid_citation_no_brackets_raises(self):
        with pytest.raises(ValidationError):
            Source(citation="1", type="rag", description="test", metadata={})

    def test_invalid_citation_nonnumeric_raises(self):
        with pytest.raises(ValidationError):
            Source(citation="[abc]", type="rag", description="test", metadata={})

    def test_invalid_source_type_raises(self):
        with pytest.raises(ValidationError):
            Source(citation="[1]", type="database", description="test", metadata={})
