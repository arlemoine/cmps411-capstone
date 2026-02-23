"""Integration tests for API key authentication."""


class TestAuthentication:

    def test_missing_key_returns_401(self, auth_client):
        response = auth_client.get("/api/conversation/conv_abc123xyz012")
        assert response.status_code == 401

    def test_wrong_key_returns_401(self, auth_client):
        response = auth_client.get(
            "/api/conversation/conv_abc123xyz012",
            headers={"X-API-Key": "completely-wrong-key"},
        )
        assert response.status_code == 401

    def test_correct_key_is_accepted(self, auth_client):
        """The correct key must be accepted — auth that rejects everything is still broken."""
        response = auth_client.get(
            "/api/conversation/conv_abc123xyz012",
            headers={"X-API-Key": "test-api-key-for-unit-tests-32ch"},
        )
        assert response.status_code != 401

    def test_error_does_not_reveal_key_value(self, auth_client):
        """The 401 body must never contain the expected key value."""
        response = auth_client.get(
            "/api/conversation/conv_abc123xyz012",
            headers={"X-API-Key": "wrong-key"},
        )
        assert "test-api-key-for-unit-tests-32ch" not in response.text

    def test_dev_mode_bypasses_auth(self, client):
        """With DEV_MODE=true, requests without a key must not receive 401."""
        response = client.get("/api/conversation/conv_abc123xyz012")
        assert response.status_code != 401
