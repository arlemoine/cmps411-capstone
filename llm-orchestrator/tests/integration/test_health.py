"""Integration tests for GET /health."""


class TestHealthEndpoint:

    def test_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_returns_correct_schema(self, client):
        data = client.get("/health").json()
        assert data["status"] == "healthy"
        assert data["version"] == "0.1.0"
        assert "timestamp" in data
        assert data["timestamp"].endswith("Z")

    def test_no_auth_required(self, auth_client):
        """Health checks must succeed without an API key — load balancers send unauthenticated probes."""
        response = auth_client.get("/health")  # no X-API-Key header
        assert response.status_code == 200
