"""
Shared pytest fixtures for the LLM Orchestrator test suite.

A fixture is a function that sets up (and tears down) something a test needs.
pytest injects fixtures into tests by matching the fixture name to the test's
argument list. Fixtures defined here are available to every test in this
directory and all subdirectories.
"""

import os
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session", autouse=True)
def set_cognito_env():
    """
    Set required Cognito environment variables for the entire test session.

    scope="session" means this runs once for all tests combined, not once per test.
    autouse=True means it applies automatically — tests do not need to request it.

    These values are syntactically valid but not real Cognito resources.
    They satisfy the lifespan() startup validation so the app starts without
    error. Individual tests use app.dependency_overrides to bypass actual JWT
    verification — these env vars are never used to make real JWKS calls.

    setdefault is used so that real env vars (e.g. in a CI environment with a
    live Cognito pool) are preserved rather than overwritten.
    """
    os.environ.setdefault("COGNITO_REGION", "us-east-1")
    os.environ.setdefault("COGNITO_USER_POOL_ID", "us-east-1_TestPool")
    os.environ.setdefault("COGNITO_CLIENT_ID", "test-client-id")
    yield


@pytest.fixture
def client():
    """
    A fresh TestClient for each test, with get_current_user overridden to
    return a fixed test principal. This is the standard auth bypass for all
    tests that are not specifically testing authentication behaviour.

    app.dependency_overrides is the FastAPI-blessed pattern for dependency
    injection in tests. It is preferred over env var manipulation because:
    - It does not alter the auth code's runtime behaviour
    - It is not affected by module import caching
    - Override is scoped to this fixture and cleared in teardown

    Use this fixture for all tests that are not specifically testing auth.
    """
    from main import app
    from auth import get_current_user, UserPrincipal

    test_principal = UserPrincipal(sub="test-sub-abc123")
    app.dependency_overrides[get_current_user] = lambda: test_principal
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def auth_client():
    """
    A TestClient with NO dependency_override on get_current_user.

    Use this fixture in tests that exercise the real JWT verification path —
    confirming 401 on missing/invalid/malformed tokens. Since there is no real
    Cognito available in tests, all requests without a valid JWT will return 401.

    raise_server_exceptions=False ensures HTTP error responses (including 401)
    are returned as response objects rather than being raised as exceptions.
    """
    from main import app
    from auth import get_current_user, _fetch_jwks

    app.dependency_overrides.pop(get_current_user, None)
    _fetch_jwks.cache_clear()
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        _fetch_jwks.cache_clear()
