"""Unit tests for RAGService (Phase 2 refactored interface).

RAGService is now retrieval-only — it no longer generates responses.
BedrockService dependency has been removed.
"""

import pytest
from unittest.mock import MagicMock
from botocore.exceptions import ClientError

from models import Source
import services.rag_service as rag_module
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


# ── Tests: RAGService.__init__ ────────────────────────────────────────────────


class TestRAGServiceInit:

    def test_init_does_not_accept_bedrock_service(self):
        """RAGService no longer takes a bedrock_service argument."""
        import inspect
        sig = inspect.signature(RAGService.__init__)
        assert "bedrock_service" not in sig.parameters

    def test_init_accepts_region_and_kb_id(self):
        """RAGService accepts region and kb_id as required constructor args."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        assert service is not None


# ── Tests: retrieve() ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestRAGServiceRetrieve:

    async def test_retrieve_returns_chunk_list(self):
        """retrieve() returns a list of dicts with text and uri."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())

        chunks = await service.retrieve("What is diabetes?")

        assert isinstance(chunks, list)
        assert len(chunks) == 2
        assert "text" in chunks[0]
        assert "uri" in chunks[0]

    async def test_retrieve_passes_query_to_kb(self):
        """retrieve() passes the query text to the KB retrieve call."""
        mock_client = make_mock_kb_client()
        service = RAGService(region="us-east-1", kb_id="kb-test", client=mock_client)

        await service.retrieve("Warfarin interactions")

        call_kwargs = mock_client.retrieve.call_args.kwargs
        assert call_kwargs["knowledgeBaseId"] == "kb-test"
        assert call_kwargs["retrievalQuery"]["text"] == "Warfarin interactions"

    async def test_retrieve_returns_empty_list_for_no_results(self):
        """retrieve() returns [] when the KB finds no matching chunks."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client([]))

        chunks = await service.retrieve("Very obscure query")

        assert chunks == []

    async def test_retrieve_raises_rag_service_error_on_client_error(self):
        """retrieve() wraps KB ClientError in RAGServiceError."""
        mock_client = MagicMock()
        mock_client.retrieve.side_effect = ClientError(
            {"Error": {"Code": "ResourceNotFoundException", "Message": "KB not found"}},
            "Retrieve",
        )
        service = RAGService(region="us-east-1", kb_id="kb-bad", client=mock_client)

        with pytest.raises(RAGServiceError):
            await service.retrieve("What is diabetes?")


# ── Tests: format_tool_result() ───────────────────────────────────────────────


class TestRAGServiceFormatToolResult:

    def test_format_tool_result_numbers_chunks_sequentially(self):
        """format_tool_result() formats chunks as [1] text\\n[2] text..."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = [
            {"text": "First chunk", "uri": "s3://bucket/a.pdf"},
            {"text": "Second chunk", "uri": "s3://bucket/b.pdf"},
        ]

        result = service.format_tool_result(chunks)

        assert "[1] First chunk" in result
        assert "[2] Second chunk" in result

    def test_format_tool_result_empty_chunks_returns_no_results_message(self):
        """format_tool_result() returns a descriptive message when chunks list is empty."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())

        result = service.format_tool_result([])

        assert "No relevant clinical documents found" in result

    def test_format_tool_result_single_chunk(self):
        """format_tool_result() correctly formats a single chunk."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = [{"text": "Only chunk", "uri": "s3://bucket/doc.pdf"}]

        result = service.format_tool_result(chunks)

        assert result == "[1] Only chunk"


# ── Tests: build_sources() ────────────────────────────────────────────────────


class TestRAGServiceBuildSources:

    def test_build_sources_returns_source_list(self):
        """build_sources() converts chunks into Source objects."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = [{"text": "Content", "uri": "s3://bucket/file.pdf"}]

        sources = service.build_sources(chunks)

        assert len(sources) == 1
        assert isinstance(sources[0], Source)
        assert sources[0].type == "rag"

    def test_build_sources_numbers_citations(self):
        """build_sources() assigns [1], [2], [3]... citations to chunks in order."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = [
            {"text": "Chunk one", "uri": "s3://bucket/a.pdf"},
            {"text": "Chunk two", "uri": "s3://bucket/b.pdf"},
        ]

        sources = service.build_sources(chunks)

        assert sources[0].citation == "[1]"
        assert sources[1].citation == "[2]"

    def test_build_sources_derives_title_from_uri(self):
        """build_sources() sets a human-readable title by parsing the filename."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = [{"text": "Content", "uri": "s3://bucket/docs/diabetes_management_protocol.md"}]

        sources = service.build_sources(chunks)

        assert sources[0].title == "Diabetes Management Protocol"

    def test_build_sources_preserves_acronyms_in_title(self):
        """build_sources() keeps all-uppercase words intact."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = [{"text": "Content", "uri": "s3://bucket/docs/HIPAA_compliance_guide.pdf"}]

        sources = service.build_sources(chunks)

        assert sources[0].title == "HIPAA Compliance Guide"

    def test_build_sources_empty_chunks_returns_empty_list(self):
        """build_sources() returns [] for empty input."""
        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())

        sources = service.build_sources([])

        assert sources == []


# ── Tests: presigned URLs ─────────────────────────────────────────────────────


class TestRAGServicePresignedUrls:

    def test_build_sources_generates_presigned_url(self):
        """build_sources() sets a presigned HTTPS URL on each source."""
        chunks = [{"text": "Content", "uri": "s3://my-bucket/my-doc.pdf"}]
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.return_value = (
            "https://my-bucket.s3.amazonaws.com/my-doc.pdf?X-Amz-Signature=abc"
        )
        service = RAGService(
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
            s3_client=mock_s3,
        )

        sources = service.build_sources(chunks)

        assert sources[0].url.startswith("https://")

    def test_build_sources_url_is_empty_when_presign_fails(self):
        """build_sources() returns empty url string when generate_presigned_url raises."""
        chunks = [{"text": "Content", "uri": "s3://my-bucket/my-doc.pdf"}]
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.side_effect = Exception("Access denied")
        service = RAGService(
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
            s3_client=mock_s3,
        )

        sources = service.build_sources(chunks)

        assert sources[0].url == ""

    def test_build_sources_url_is_empty_when_uri_is_blank(self):
        """build_sources() skips presigning and returns empty url when uri is blank."""
        chunks = [{"text": "Content", "uri": ""}]
        mock_s3 = MagicMock()
        service = RAGService(
            region="us-east-1",
            kb_id="kb-123",
            client=make_mock_kb_client(chunks),
            s3_client=mock_s3,
        )

        sources = service.build_sources(chunks)

        assert sources[0].url == ""
        mock_s3.generate_presigned_url.assert_not_called()


@pytest.mark.asyncio
class TestRAGServiceObservability:

    async def test_retrieve_success_emits_duration_metric_and_event(self, monkeypatch):
        """Successful retrieve emits stage-level completion telemetry."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(rag_module, "emit_event", event_spy)
        monkeypatch.setattr(rag_module, "emit_metric", metric_spy)
        monkeypatch.setattr(rag_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(rag_module, "stage_timer_elapsed_ms", lambda _start: 11.5)

        service = RAGService(region="us-east-1", kb_id="kb-123", client=make_mock_kb_client())
        chunks = await service.retrieve("What is diabetes?")

        assert len(chunks) == 2
        metric_calls = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.rag.duration_ms"
        ]
        assert metric_calls
        metric_dims = metric_calls[-1].kwargs["dimensions"]
        assert metric_dims["status"] == "success"
        assert metric_dims["stage"] == "rag.retrieve"

        event_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.rag.retrieve.completed"
        ]
        assert event_calls
        event_fields = event_calls[-1].kwargs["fields"]
        assert event_fields["stage"] == "rag.retrieve"
        assert event_fields["status"] == "success"
        assert event_fields["duration_ms"] >= 0
        assert event_fields["chunk_count"] == 2

    async def test_retrieve_error_emits_error_metric_and_event(self, monkeypatch):
        """Client errors emit error telemetry before RAGServiceError is raised."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(rag_module, "emit_event", event_spy)
        monkeypatch.setattr(rag_module, "emit_metric", metric_spy)
        monkeypatch.setattr(rag_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(rag_module, "stage_timer_elapsed_ms", lambda _start: 9.0)

        mock_client = MagicMock()
        mock_client.retrieve.side_effect = ClientError(
            {"Error": {"Code": "ResourceNotFoundException", "Message": "KB not found"}},
            "Retrieve",
        )
        service = RAGService(region="us-east-1", kb_id="kb-bad", client=mock_client)

        with pytest.raises(RAGServiceError):
            await service.retrieve("Missing")

        metric_calls = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.rag.duration_ms"
        ]
        assert metric_calls
        assert metric_calls[-1].kwargs["dimensions"]["status"] == "error"

        event_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.rag.retrieve.completed"
        ]
        assert event_calls
        fields = event_calls[-1].kwargs["fields"]
        assert fields["stage"] == "rag.retrieve"
        assert fields["status"] == "error"
        assert fields["duration_ms"] >= 0
        assert fields["error_class"] == "RAGServiceError"
