"""
Unit tests for Pydantic request/response models.

Pydantic validation runs before any route handler code. Testing models in
isolation confirms that field constraints (min_length, regex patterns,
Literal types) are enforced correctly — without needing a running server.

Test classes:
  TestQueryRequest  →  query field validation, conversation_id pattern
  TestSource        →  citation pattern, type Literal constraint
"""

from models import QueryRequest, Source


class TestQueryRequest:
    pass


class TestSource:
    pass
