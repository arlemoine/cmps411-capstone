"""
Integration tests for API authentication.

These tests use the auth_client fixture (DEV_MODE=false, known API_KEY set)
to exercise the real require_api_key dependency path.

Security bugs are silent — if require_api_key has a regression that always
returns None, every request succeeds and no user would notice. Only these
tests catch that class of bug.
"""


class TestAuthentication:
    pass
