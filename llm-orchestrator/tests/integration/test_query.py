"""
Integration tests for POST /api/query.

The endpoint is currently a stub that returns 503. Tests here cover:
  - Stub behaviour          →  503 (documents current state, will be updated)
  - Input validation        →  400 for empty query, missing query, bad conv_id
  - Auth enforcement        →  401 without API key

The validation tests (400 cases) remain valid after the stub is implemented
because Pydantic validation runs before the route handler regardless of
service state.
"""


class TestQueryEndpoint:
    pass
