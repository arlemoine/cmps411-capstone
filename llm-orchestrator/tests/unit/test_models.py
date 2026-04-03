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
        req = QueryRequest(query="Follow up question", conversation_id="3fa85f64-5717-4562-b3fc-2c963f66afa6")
        assert req.conversation_id == "3fa85f64-5717-4562-b3fc-2c963f66afa6"

    def test_empty_query_raises(self):
        with pytest.raises(ValidationError):
            QueryRequest(query="")

    def test_missing_query_raises(self):
        with pytest.raises(ValidationError):
            QueryRequest()

    def test_invalid_conversation_id_pattern_raises(self):
        """Each of these violates the UUID pattern in a different way."""
        invalid_ids = [
            "conv_abc123xyz012",    # old conv_ format
            "not-a-uuid",           # wrong structure
            "3fa85f64-5717-4562-b3fc",  # too short
            "3fa85f64-5717-4562-b3fc-2c963f66afa6-extra",  # too long
            "zzzzzzzz-5717-4562-b3fc-2c963f66afa6",  # non-hex chars
            "3fa85f645717-4562-b3fc-2c963f66afa6",   # missing separator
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
            title="Clinical Guidelines Document",
            url="https://presigned-url",
        )
        assert source.citation == "[1]"
        assert source.type == "rag"

    def test_valid_mcp_source(self):
        source = Source(
            citation="[2]",
            type="mcp",
            title="Patient Labs",
        )
        assert source.type == "mcp"

    def test_invalid_citation_no_brackets_raises(self):
        with pytest.raises(ValidationError):
            Source(citation="1", type="rag", title="test")

    def test_invalid_citation_nonnumeric_raises(self):
        with pytest.raises(ValidationError):
            Source(citation="[abc]", type="rag", title="test")

    def test_invalid_source_type_raises(self):
        with pytest.raises(ValidationError):
            Source(citation="[1]", type="database", title="test")
