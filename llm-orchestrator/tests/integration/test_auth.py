"""Integration tests for Cognito JWT Bearer token authentication."""

import base64
import json


class TestAuthentication:

    def test_missing_authorization_header_returns_401(self, auth_client):
        """Requests with no Authorization header must be rejected with 401."""
        response = auth_client.get("/api/conversation/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 401

    def test_non_bearer_scheme_returns_401(self, auth_client):
        """Basic auth or other non-Bearer schemes must not be accepted."""
        response = auth_client.get(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        assert response.status_code == 401

    def test_malformed_bearer_token_returns_401(self, auth_client):
        """A Bearer token that is not a valid JWT must be rejected."""
        response = auth_client.get(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            headers={"Authorization": "Bearer this-is-not-a-jwt"},
        )
        assert response.status_code == 401

    def test_401_response_has_error_field_not_detail(self, auth_client):
        """401 responses must use the spec's {"error": "..."} shape, not FastAPI's {"detail": "..."}."""
        response = auth_client.get("/api/conversation/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 401
        body = response.json()
        assert "error" in body
        assert "detail" not in body

    def test_401_does_not_leak_token_internals(self, auth_client):
        """The 401 response body and headers must not contain token content.

        Constructs a fake JWT with a known kid value in the header to verify
        that kid does not appear in the error response.
        """
        header = base64.urlsafe_b64encode(
            json.dumps({"alg": "RS256", "kid": "sentinel-kid-value"}).encode()
        ).rstrip(b"=").decode()
        fake_token = f"Bearer {header}.payload.signature"

        response = auth_client.get(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            headers={"Authorization": fake_token},
        )
        assert response.status_code == 401
        assert "sentinel-kid-value" not in response.text
        for header_value in response.headers.values():
            assert "sentinel-kid-value" not in header_value

    def test_authenticated_request_is_accepted(self, client):
        """With a valid (overridden) principal, protected endpoints must not return 401."""
        response = client.get("/api/conversation/00000000-0000-0000-0000-000000000001")
        # 404 is expected (conversation doesn't exist); auth passed if we get past auth
        assert response.status_code == 404

    def test_health_endpoint_requires_no_auth(self, auth_client):
        """Health checks must succeed without any Authorization header."""
        response = auth_client.get("/health")
        assert response.status_code == 200

    def test_jwks_unavailable_returns_503(self, auth_client):
        """When Cognito JWKS endpoint is unreachable the response must be 503."""
        import base64
        import json
        import requests
        from unittest.mock import patch

        def _b64(data: dict | bytes) -> str:
            raw = json.dumps(data, separators=(",", ":")).encode() if isinstance(data, dict) else data
            return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

        # All three segments must be valid base64 so get_unverified_header succeeds
        # and execution reaches _fetch_jwks before the signature check.
        fake_token = ".".join([
            _b64({"alg": "RS256", "kid": "test-kid"}),
            _b64({"sub": "test", "token_use": "access"}),
            _b64(b"fakesignature"),
        ])

        with patch.object(requests, "get", side_effect=requests.ConnectionError("Cognito unreachable")):
            response = auth_client.get(
                "/api/conversation/00000000-0000-0000-0000-000000000001",
                headers={"Authorization": f"Bearer {fake_token}"},
            )
        assert response.status_code == 503
