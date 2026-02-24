"""Unit tests for RAGService.

TDD cycle — these tests are written BEFORE the implementation.
They will fail until src/services/rag_service.py is implemented.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from botocore.exceptions import ClientError

from models import QueryResponse
from services.bedrock_service import BedrockServiceError
from services.rag_service import RAGService, RAGServiceError


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_mock_kb_client(chunks: list[dict] | None = None) -> MagicMock:
    """Return a mock boto3 bedrock-agent-runtime client.

    Each chunk in ``chunks`` should be a dict with ``text`` and ``uri`` keys.
    Defaults to two chunks if not provided.
    """
    if chunks is None:
        chunks = [
            {"text": "Diabetes is a chronic condition...", "uri": "s3://bucket/doc1.pdf"},
            {"text": "Symptoms include increased thirst...", "uri": "s3://bucket/doc2.pdf"},
        ]

    mock_client = MagicMock()
    mock_client.retrieve.return_value = {
        "retrievalResults": [
            {
                "content": {"text": chunk["text"]},
                "location": {"s3Location": {"uri": chunk["uri"]}},
                "score": 0.9,
            }
            for chunk in chunks
        ]
    }
    return mock_client


def make_mock_bedrock(response_text: str = "Based on the documents, diabetes is...") -> AsyncMock:
    """Return a mock BedrockService whose invoke() returns response_text."""
    mock = AsyncMock()
    mock.invoke.return_value = response_text
    return mock


# ── Tests ─────────────────────────────────────────────────────────────────────


class TestRAGServiceQuery:

    async def test_query_returns_query_response(self):
        """query() returns a QueryResponse instance."""
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(),
        )

        result = await service.query("What is diabetes?", [])

        assert isinstance(result, QueryResponse)

    async def test_query_response_has_text(self):
        """query() populates the response field with the Bedrock model's output."""
        service = RAGService(
            bedrock_service=make_mock_bedrock("Diabetes is a metabolic disorder."),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(),
        )

        result = await service.query("What is diabetes?", [])

        assert result.response == "Diabetes is a metabolic disorder."

    async def test_query_builds_sources_from_chunks(self):
        """query() converts KB retrieval results into Source objects."""
        chunks = [{"text": "Clinical info about diabetes", "uri": "s3://bucket/file.pdf"}]
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        result = await service.query("Tell me about diabetes", [])

        assert len(result.sources) == 1
        assert result.sources[0].type == "rag"
        assert result.sources[0].title == "File"

    async def test_query_numbers_citations_sequentially(self):
        """query() assigns [1], [2], [3]... citations to chunks in order."""
        chunks = [
            {"text": "Chunk one", "uri": "s3://bucket/a.pdf"},
            {"text": "Chunk two", "uri": "s3://bucket/b.pdf"},
            {"text": "Chunk three", "uri": "s3://bucket/c.pdf"},
        ]
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        result = await service.query("Query", [])

        assert result.sources[0].citation == "[1]"
        assert result.sources[1].citation == "[2]"
        assert result.sources[2].citation == "[3]"

    async def test_query_includes_context_in_prompt(self):
        """query() embeds retrieved chunk text into the messages sent to Bedrock."""
        chunks = [{"text": "Warfarin interacts with aspirin.", "uri": "s3://bucket/x.pdf"}]
        mock_bedrock = make_mock_bedrock()
        service = RAGService(
            bedrock_service=mock_bedrock,
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        await service.query("What interacts with warfarin?", [])

        # The chunk text must appear somewhere in the messages passed to invoke()
        call_args = mock_bedrock.invoke.call_args
        messages = call_args.kwargs.get("messages") or call_args.args[1]
        full_text = " ".join(m["content"] for m in messages)
        assert "Warfarin interacts with aspirin." in full_text

    async def test_query_passes_conversation_history(self):
        """query() includes prior conversation turns in the messages sent to Bedrock."""
        mock_bedrock = make_mock_bedrock()
        service = RAGService(
            bedrock_service=mock_bedrock,
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(),
        )
        history = [
            {"role": "user", "content": "What is insulin?"},
            {"role": "assistant", "content": "Insulin is a hormone..."},
        ]

        await service.query("Follow-up question", history)

        call_args = mock_bedrock.invoke.call_args
        messages = call_args.kwargs.get("messages") or call_args.args[1]
        roles = [m["role"] for m in messages]
        assert "user" in roles
        assert "assistant" in roles

    async def test_query_handles_empty_kb_results(self):
        """query() still returns a response when the KB finds no matching chunks."""
        service = RAGService(
            bedrock_service=make_mock_bedrock("I don't have specific information on that."),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks=[]),
        )

        result = await service.query("Very obscure question", [])

        assert isinstance(result, QueryResponse)
        assert result.sources == []

    async def test_query_raises_rag_service_error_on_retrieve_failure(self):
        """query() wraps KB ClientError in RAGServiceError (consistent error handling)."""
        mock_client = MagicMock()
        mock_client.retrieve.side_effect = ClientError(
            {"Error": {"Code": "ResourceNotFoundException", "Message": "KB not found"}},
            "Retrieve",
        )
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-bad",
            client=mock_client,
        )

        with pytest.raises(RAGServiceError):
            await service.query("What is diabetes?", [])

    async def test_query_raises_on_bedrock_failure_after_retrieve(self):
        """query() propagates BedrockServiceError when Bedrock fails after KB retrieval."""
        mock_bedrock = AsyncMock()
        mock_bedrock.invoke.side_effect = BedrockServiceError("Model unavailable")
        service = RAGService(
            bedrock_service=mock_bedrock,
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(),
        )

        with pytest.raises(BedrockServiceError):
            await service.query("What is diabetes?", [])

    async def test_query_raises_on_malformed_kb_response(self):
        """query() raises when a KB result is missing the expected 'text' field."""
        mock_client = MagicMock()
        mock_client.retrieve.return_value = {
            "retrievalResults": [
                {
                    "content": {},  # missing 'text' key
                    "location": {"s3Location": {"uri": "s3://bucket/doc.pdf"}},
                }
            ]
        }
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=mock_client,
        )

        with pytest.raises(Exception):
            await service.query("What is diabetes?", [])

    async def test_query_stores_source_uri(self):
        """query() stores the S3 URI directly on the source."""
        chunks = [{"text": "Some content", "uri": "s3://my-bucket/my-doc.pdf"}]
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        result = await service.query("Query", [])

        assert result.sources[0].uri == "s3://my-bucket/my-doc.pdf"

    async def test_query_derives_title_from_uri(self):
        """query() sets a human-readable title by parsing the filename."""
        chunks = [
            {"text": "Content", "uri": "s3://bucket/docs/diabetes_management_protocol.md"},
        ]
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        result = await service.query("Query", [])

        assert result.sources[0].title == "Diabetes Management Protocol"

    async def test_query_title_preserves_acronyms(self):
        """query() keeps all-uppercase words intact instead of lowercasing them."""
        chunks = [
            {"text": "Content", "uri": "s3://bucket/docs/HIPAA_compliance_guide.pdf"},
        ]
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        result = await service.query("Query", [])

        assert result.sources[0].title == "HIPAA Compliance Guide"

    async def test_query_title_handles_missing_uri(self):
        """query() produces an empty title gracefully when the URI is blank."""
        chunks = [{"text": "Content", "uri": ""}]
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
        )

        result = await service.query("Query", [])

        assert result.sources[0].title == ""


class TestRAGServicePresignedUrls:

    async def test_query_generates_presigned_url(self):
        """query() sets a presigned HTTPS URL on each source."""
        chunks = [{"text": "Content", "uri": "s3://my-bucket/my-doc.pdf"}]
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.return_value = (
            "https://my-bucket.s3.amazonaws.com/my-doc.pdf?X-Amz-Signature=abc"
        )
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
            s3_client=mock_s3,
        )

        result = await service.query("Query", [])

        assert result.sources[0].url.startswith("https://")

    async def test_query_url_is_empty_when_presign_fails(self):
        """query() returns an empty url string when generate_presigned_url raises."""
        chunks = [{"text": "Content", "uri": "s3://my-bucket/my-doc.pdf"}]
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.side_effect = Exception("Access denied")
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
            s3_client=mock_s3,
        )

        result = await service.query("Query", [])

        assert result.sources[0].url == ""

    async def test_query_url_is_empty_when_uri_is_blank(self):
        """query() skips presigning and returns empty url when uri is blank."""
        chunks = [{"text": "Content", "uri": ""}]
        mock_s3 = MagicMock()
        service = RAGService(
            bedrock_service=make_mock_bedrock(),
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
            s3_client=mock_s3,
        )

        result = await service.query("Query", [])

        assert result.sources[0].url == ""
        mock_s3.generate_presigned_url.assert_not_called()
