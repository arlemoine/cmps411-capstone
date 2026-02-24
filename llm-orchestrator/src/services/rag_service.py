"""RAG service — retrieves from Bedrock Knowledge Base and generates responses."""

import asyncio
import logging

import boto3
from botocore.exceptions import ClientError

from models import QueryResponse, Source
from services.bedrock_service import BedrockService

logger = logging.getLogger("orchestrator.rag")


class RAGServiceError(Exception):
    """Raised when the Bedrock Knowledge Base retrieve call fails."""


_SYSTEM_PROMPT = (
    "You are a helpful healthcare information assistant. "
    "Answer the user's question using ONLY the provided context. "
    "Cite your sources inline using the numbered references provided, e.g. [1], [2]. "
    "If the context does not contain enough information to answer the question, "
    "say so clearly rather than speculating."
)


class RAGService:
    """Retrieves relevant documents from Bedrock Knowledge Base and generates responses."""

    def __init__(
        self,
        bedrock_service: BedrockService,
        region: str,
        kb_id: str,
        client=None,
        s3_client=None,
    ) -> None:
        self._bedrock = bedrock_service
        self._kb_id = kb_id
        self._region = region
        self._client = client or boto3.client("bedrock-agent-runtime", region_name=region)
        self._s3 = s3_client or boto3.client("s3", region_name=region)

    async def query(self, query: str, conversation_history: list[dict]) -> QueryResponse:
        """Retrieve context from the Knowledge Base and generate a cited response.

        Args:
            query: The user's current question.
            conversation_history: Prior messages as [{role, content, ...}, ...].

        Returns:
            A QueryResponse with the generated response text and cited sources.
            The ``conversation_id`` field is left as an empty string — the caller
            (endpoint) is responsible for filling it in.
        """
        chunks = await self._retrieve(query)
        context_block = self._build_context_block(chunks)

        user_content = query
        if context_block:
            user_content = f"{query}\n\nContext:\n{context_block}"

        messages = [*conversation_history, {"role": "user", "content": user_content}]
        response_text = await self._bedrock.invoke(_SYSTEM_PROMPT, messages=messages)

        return QueryResponse(
            conversation_id="",
            response=response_text,
            sources=self._build_sources(chunks),
        )

    async def _retrieve(self, query: str) -> list[dict]:
        """Call the Knowledge Base and return normalized chunks."""
        try:
            response = await asyncio.to_thread(
                self._client.retrieve,
                knowledgeBaseId=self._kb_id,
                retrievalQuery={"text": query},
            )
        except ClientError as exc:
            raise RAGServiceError(f"Knowledge Base retrieve failed: {exc}") from exc

        return [
            {
                "text": result["content"]["text"],
                "uri": result.get("location", {}).get("s3Location", {}).get("uri", ""),
            }
            for result in response.get("retrievalResults", [])
        ]

    def _build_context_block(self, chunks: list[dict]) -> str:
        """Format numbered chunks for the user message context section."""
        return "\n".join(f"[{i + 1}] {chunk['text']}" for i, chunk in enumerate(chunks))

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

    def _build_sources(self, chunks: list[dict]) -> list[Source]:
        """Build Source objects from retrieved chunks."""
        return [
            Source(
                citation=f"[{i + 1}]",
                type="rag",
                title=_uri_to_title(chunk["uri"]),
                uri=chunk["uri"],
                url=self._presign(chunk["uri"]),
            )
            for i, chunk in enumerate(chunks)
        ]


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
