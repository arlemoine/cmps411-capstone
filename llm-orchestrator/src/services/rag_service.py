"""RAG service — retrieves documents from Bedrock Knowledge Base.

This service is retrieval-only. Response generation is handled by the
QueryRouter, which uses Bedrock tool_use to orchestrate RAG and MCP together.
"""

import asyncio
import copy
import logging

import boto3
from botocore.exceptions import ClientError

from models import Source
from observability import (
    ObservabilityConfig,
    emit_event,
    emit_metric,
    stage_timer_elapsed_ms,
    stage_timer_start,
)

logger = logging.getLogger("orchestrator.rag")

_RAG_TOOL_SPEC = {
    "toolSpec": {
        "name": "search_clinical_documents",
        "description": (
            "Search clinical documentation, treatment protocols, and medical knowledge base. "
            "Use this for questions about medical conditions, clinical guidelines, and general healthcare topics."
        ),
        "inputSchema": {
            "json": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query to run against clinical documents",
                    }
                },
                "required": ["query"],
            }
        },
    }
}


class RAGServiceError(Exception):
    """Raised when the Bedrock Knowledge Base retrieve call fails."""


class RAGService:
    """Retrieves relevant document chunks from Bedrock Knowledge Base."""

    def __init__(
        self,
        region: str,
        kb_id: str,
        client=None,
        s3_client=None,
        obs_config: ObservabilityConfig | None = None,
    ) -> None:
        self._kb_id = kb_id
        self._region = region
        self._client = client or boto3.client("bedrock-agent-runtime", region_name=region)
        self._s3 = s3_client or boto3.client("s3", region_name=region)
        self._obs_config = obs_config

    @property
    def tool_spec(self) -> dict:
        """Return the tool spec dict that describes the RAG retrieval tool."""
        return copy.deepcopy(_RAG_TOOL_SPEC)

    async def retrieve(self, query: str) -> list[dict]:
        """Call the Knowledge Base and return normalized chunks.

        Args:
            query: The search query to run against the Knowledge Base.

        Returns:
            List of dicts with ``text`` and ``uri`` keys.

        Raises:
            RAGServiceError: If the Knowledge Base call fails.
        """
        stage_name = "rag.retrieve"
        query_length_bin = _query_length_bin(query)
        retrieve_start = stage_timer_start()
        try:
            response = await asyncio.to_thread(
                self._client.retrieve,
                knowledgeBaseId=self._kb_id,
                retrievalQuery={"text": query},
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "ClientError")
            duration_ms = stage_timer_elapsed_ms(retrieve_start)
            emit_event(
                "orchestrator.rag.retrieve.completed",
                fields={
                    "stage": stage_name,
                    "status": "error",
                    "duration_ms": round(duration_ms, 3),
                    "query_length_bin": query_length_bin,
                    "error_class": "RAGServiceError",
                    "error_code": error_code,
                },
                level="error",
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.rag.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={
                    "stage": stage_name,
                    "status": "error",
                    "query_length_bin": query_length_bin,
                    "error_class": "RAGServiceError",
                },
                fields={"error_code": error_code},
                config=self._obs_config,
            )
            raise RAGServiceError(f"Knowledge Base retrieve failed: {exc}") from exc

        chunks = [
            {
                "text": result["content"]["text"],
                "uri": result.get("location", {}).get("s3Location", {}).get("uri", ""),
            }
            for result in response.get("retrievalResults", [])
        ]

        duration_ms = stage_timer_elapsed_ms(retrieve_start)
        emit_event(
            "orchestrator.rag.retrieve.completed",
            fields={
                "stage": stage_name,
                "status": "success",
                "duration_ms": round(duration_ms, 3),
                "query_length_bin": query_length_bin,
                "chunk_count": len(chunks),
            },
            config=self._obs_config,
        )
        emit_metric(
            "orchestrator.rag.duration_ms",
            duration_ms,
            unit="Milliseconds",
            dimensions={
                "stage": stage_name,
                "status": "success",
                "query_length_bin": query_length_bin,
            },
            fields={"chunk_count": len(chunks)},
            config=self._obs_config,
        )

        return chunks

    def format_tool_result(self, chunks: list[dict]) -> str:
        """Format retrieved chunks as numbered lines for use as a tool result.

        Returns text in the form "[1] chunk text\\n[2] chunk text...", suitable
        for embedding in a Bedrock tool_result content block so that Claude can
        reference sources by number in its response.
        """
        if not chunks:
            return "No relevant clinical documents found for this query."
        return "\n".join(f"[{i + 1}] {chunk['text']}" for i, chunk in enumerate(chunks))

    def build_sources(self, chunks: list[dict]) -> list[Source]:
        """Build Source objects from retrieved chunks, with presigned URLs."""
        return [
            Source(
                citation=f"[{i + 1}]",
                type="rag",
                title=_uri_to_title(chunk["uri"]),
                description=chunk["text"],
                url=self._presign(chunk["uri"]),
            )
            for i, chunk in enumerate(chunks)
        ]

    def _presign(self, s3_uri: str, expires: int = 3600) -> str:
        """Return a presigned HTTPS URL for the given S3 URI, or empty string on failure."""
        if not s3_uri:
            return ""
        try:
            without_scheme = s3_uri.removeprefix("s3://")
            bucket, _, key = without_scheme.partition("/")
            return self._s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=expires,
            )
        except Exception:
            logger.warning("Failed to generate presigned URL for %s", s3_uri)
            return ""


def _uri_to_title(uri: str) -> str:
    """Derive a human-readable document title from an S3 URI.

    s3://bucket/docs/diabetes_management_protocol.md → 'Diabetes Management Protocol'
    s3://bucket/docs/HIPAA_compliance_guide.pdf      → 'HIPAA Compliance Guide'

    Words that are already all-uppercase (acronyms) are preserved as-is.
    """
    if not uri:
        return ""
    filename = uri.rsplit("/", 1)[-1]
    name = filename.rsplit(".", 1)[0]
    words = name.replace("_", " ").split()
    return " ".join(word if word.isupper() else word.capitalize() for word in words)


def _query_length_bin(query: str) -> str:
    """Return a coarse query-length bucket for non-sensitive telemetry dimensions."""
    length = len((query or "").strip())
    if length <= 50:
        return "0_50"
    if length <= 200:
        return "51_200"
    return "201_plus"
