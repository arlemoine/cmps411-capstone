"""
Pydantic request and response models for the LLM Orchestrator API.
Centralized here so main.py stays focused on routing/middleware,
and so services can import shared types without circular dependencies.
"""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


# ── Request Models ────────────────────────────────────────────────


class QueryRequest(BaseModel):
    """POST /api/query request body."""

    query: str = Field(..., min_length=1, description="The user's question")
    conversation_id: Optional[str] = Field(
        None,
        pattern=r"^conv_[a-z0-9]{12}$",
        description="Optional conversation ID for multi-turn conversations",
    )


# ── Shared Models ─────────────────────────────────────────────────


class Source(BaseModel):
    """A single citation source attached to a response."""

    citation: str = Field(..., pattern=r"^\[\d+\]$", examples=["[1]"])
    type: Literal["rag", "mcp"]
    description: str
    metadata: Dict[str, Any]


class Message(BaseModel):
    """A single message in a conversation."""

    role: Literal["user", "assistant"]
    content: str
    sources: Optional[List[Source]] = None


# ── Response Models ───────────────────────────────────────────────


class HealthResponse(BaseModel):
    """GET /health response."""

    status: str
    version: str
    timestamp: str


class QueryResponse(BaseModel):
    """POST /api/query response."""

    conversation_id: str
    response: str
    sources: List[Source]


class ConversationHistoryResponse(BaseModel):
    """GET /api/conversation/{conversation_id} response."""

    conversation_id: str
    messages: List[Message]
    message_count: int


class ErrorResponse(BaseModel):
    """Standard error response body."""

    error: str
