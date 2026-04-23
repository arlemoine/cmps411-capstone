"""
Pydantic request and response models, internal dataclasses, and domain
exceptions for the LLM Orchestrator API. Centralized here so main.py stays
focused on routing/middleware, and so services can import shared types without
circular dependencies.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field, field_serializer


# ── Request Models ────────────────────────────────────────────────


class QueryRequest(BaseModel):
    """POST /api/query request body."""

    query: str = Field(..., min_length=1, description="The user's question")
    conversation_id: Optional[str] = Field(
        None,
        pattern=r"(?i)^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
        description="Optional conversation ID (UUID) for multi-turn conversations",
    )


class UpdateConversationTitleRequest(BaseModel):
    """PATCH /api/conversation/{id} request body."""

    title: str = Field(..., min_length=1, max_length=200, description="The new conversation title")


# ── Shared Models ─────────────────────────────────────────────────


class Source(BaseModel):
    """A single citation source attached to a response."""

    citation: str = Field(..., pattern=r"^\[\d+\]$", examples=["[1]"])
    type: Literal["rag", "mcp"]
    title: str
    description: str = ""
    url: str = ""
    metadata: dict = Field(default_factory=dict)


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
    debug_observability: Optional[List[dict[str, Any]]] = None


class ConversationHistoryResponse(BaseModel):
    """GET /api/conversation/{conversation_id} response."""

    conversation_id: str
    messages: List[Message]
    message_count: int


class PatientSearchResult(BaseModel):
    """A single patient result from a search."""

    id: str
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: str
    age: int
    gender: str | None = None
    phone: str | None = None
    address_city: str | None = None
    address_state: str | None = None


class ConversationSummary(BaseModel):
    """A single item in a conversation listing.

    title is always present in the response but may be null — nothing
    populates it in the current implementation. Clients should render
    a fallback (e.g., the first user message) when title is null.

    first_user_message contains the content of the first user message
    in the conversation, if any exists.
    """

    conversation_id: str
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int
    first_user_message: Optional[str] = None

    @field_serializer("created_at", "updated_at")
    def serialize_dt(self, dt: datetime) -> str:
        # Strip tzinfo before formatting so the output is identical whether
        # the datetime is timezone-aware (in-memory adapter, TIMESTAMPTZ) or
        # timezone-naive (asyncpg TIMESTAMP columns), then append Z explicitly.
        return dt.replace(tzinfo=None).isoformat() + "Z"


class ConversationListResponse(BaseModel):
    """GET /api/conversations response.

    Returns all conversations owned by the authenticated user,
    sorted by updated_at DESC (most recently active first).
    No pagination — all results returned in one response.
    """

    conversations: List[ConversationSummary]
    count: int


class ErrorResponse(BaseModel):
    """Standard error response body."""

    error: str
    debug_observability: Optional[List[dict[str, Any]]] = None


class QueryErrorResponse(BaseModel):
    """Error response for POST /api/query — preserves conversation_id."""

    error: str
    conversation_id: str
    debug_observability: Optional[List[dict[str, Any]]] = None


# ── Internal Dataclasses (not part of the API contract) ───────────


@dataclass
class ToolRequest:
    """A single tool call requested by Claude in a tool_use response."""

    tool_use_id: str
    name: str
    input: dict


@dataclass
class ConverseResult:
    """Structured result from BedrockService.converse().

    stop_reason is "end_turn" when Claude has produced a final answer.
    stop_reason is "tool_use" when Claude wants to call one or more tools.

    raw_message is the full assistant message dict from Bedrock's response.
    It must be appended verbatim to the messages list before sending tool
    results back so that Claude has proper conversation context.
    """

    stop_reason: str
    text: str = ""
    tool_requests: list["ToolRequest"] = field(default_factory=list)
    raw_message: dict = field(default_factory=dict)


# ── Exceptions ────────────────────────────────────────────────────


class ConversationNotFoundError(Exception):
    """Raised when a conversation does not exist or the caller is not its owner.

    These two cases are intentionally indistinguishable to prevent enumeration
    of conversation IDs belonging to other users (non-enumerating 404 semantics).
    """


# ── SSE Helpers ───────────────────────────────────────────────────


def format_sse(event_type: str, data: dict) -> str:
    """Format a single SSE event as wire-protocol string.

    Output: ``event: <type>\\ndata: <json>\\n\\n``
    """
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"
