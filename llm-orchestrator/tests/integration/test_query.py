"""Integration tests for POST /api/query."""


class TestQueryEndpoint:

    def test_stub_returns_503(self, client):
        """Documents current stub behaviour — update this test when the endpoint is implemented."""
        response = client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 503

    def test_empty_query_returns_400(self, client):
        response = client.post("/api/query", json={"query": ""})
        assert response.status_code == 400

    def test_missing_query_field_returns_400(self, client):
        response = client.post("/api/query", json={})
        assert response.status_code == 400

    def test_invalid_conversation_id_in_body_returns_400(self, client):
        response = client.post(
            "/api/query",
            json={"query": "Follow up", "conversation_id": "not_a_valid_id"},
        )
        assert response.status_code == 400

    def test_requires_auth(self, auth_client):
        response = auth_client.post("/api/query", json={"query": "What is diabetes?"})
        assert response.status_code == 401
