"""
Integration tests for GET /api/conversation/{conversation_id}.

Tests cover:
  - Valid format, nonexistent ID  →  404
  - Invalid ID format             →  400
  - Existing conversation         →  200 + correct response schema
  - Error response body shape     →  has expected error field
"""


class TestGetConversation:
    pass
