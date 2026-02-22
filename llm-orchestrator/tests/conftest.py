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
def set_dev_mode():
    """
    Enable DEV_MODE for the entire test session.

    scope="session" means this runs once for all tests combined, not once per test.
    autouse=True means it applies automatically — tests do not need to request it.

    With DEV_MODE=true, the require_api_key dependency is bypassed so that
    most tests do not need to set up API keys. Tests that specifically test
    authentication behaviour use the auth_client fixture instead, which
    overrides this setting.
    """
    os.environ["DEV_MODE"] = "true"
    os.environ.pop("API_KEY", None)
    yield
    # Teardown: clean up after the full test session finishes.
    os.environ.pop("DEV_MODE", None)


@pytest.fixture
def client():
    """
    A fresh TestClient for each test, with DEV_MODE=true (auth bypassed).

    TestClient wraps your FastAPI app so you can call it like a real HTTP
    server without binding to a port. Because no scope is specified, a new
    client is created for each individual test, keeping tests fully isolated.

    Use this fixture for all tests that are not specifically testing auth.
    """
    from main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_client():
    """
    A TestClient with DEV_MODE disabled and a known API key set.

    Use this fixture in tests that need to exercise the real authentication
    path — verifying 401 responses, confirming the correct key is accepted,
    and testing information-disclosure behaviour.

    The key value "test-api-key-for-unit-tests-32ch" is only used in tests
    and is never a real credential.
    """
    os.environ.pop("DEV_MODE", None)
    os.environ["API_KEY"] = "test-api-key-for-unit-tests-32ch"
    from main import app
    with TestClient(app) as c:
        yield c
    # Teardown: restore DEV_MODE so subsequent tests are unaffected.
    os.environ["DEV_MODE"] = "true"
    os.environ.pop("API_KEY", None)
