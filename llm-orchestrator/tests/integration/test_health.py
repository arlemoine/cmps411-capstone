"""
Integration tests for GET /health.

These tests send real HTTP requests through the full FastAPI stack using
TestClient (from conftest.py). Unlike unit tests, they exercise middleware,
dependencies, and response serialization together.

The health endpoint is used by Docker and load balancers to determine if
the container is alive — it is the most availability-critical endpoint.
"""


class TestHealthEndpoint:
    pass
