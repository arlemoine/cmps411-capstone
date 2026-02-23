"""Integration tests for GET /api/conversation/{conversation_id}."""

from main import conversation_manager


class TestGetConversation:

    def test_valid_format_nonexistent_returns_404(self, client):
        response = client.get("/api/conversation/conv_abc123xyz012")
        assert response.status_code == 404

    def test_invalid_format_returns_400(self, client):
        response = client.get("/api/conversation/not_a_valid_id")
        assert response.status_code == 400

    def test_uppercase_id_returns_400(self, client):
        response = client.get("/api/conversation/conv_ABC123xyz012")
        assert response.status_code == 400

    def test_existing_conversation_returns_200_with_schema(self, client):
        """Seed state via the internal API, then verify the HTTP response shape."""
        conv_id = conversation_manager.create_conversation()
        conversation_manager.add_message(conv_id, "user", "Test question")

        response = client.get(f"/api/conversation/{conv_id}")
        assert response.status_code == 200

        data = response.json()
        assert data["conversation_id"] == conv_id
        assert data["message_count"] == 1
        assert data["messages"][0]["role"] == "user"
        assert data["messages"][0]["content"] == "Test question"

    def test_404_response_has_detail_field(self, client):
        """FastAPI wraps HTTPException messages in a 'detail' key."""
        data = client.get("/api/conversation/conv_abc123xyz012").json()
        assert "detail" in data
