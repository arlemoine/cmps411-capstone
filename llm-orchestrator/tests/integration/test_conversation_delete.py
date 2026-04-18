"""Integration tests for DELETE /api/conversation/{conversation_id}."""

from fastapi.testclient import TestClient

from .test_conversation import _seed_conversation, _run_with_fresh_pool

_USER_A_SUB = "test-sub-abc123"   # matches conftest 'client' fixture
_USER_B_SUB = "test-sub-user-b"


def _count_messages_for_conv(app, conv_id: str) -> int:
    """Return the number of messages stored for a conversation (queries DB directly)."""
    async def _q(pool):
        async with pool.acquire() as conn:
            return await conn.fetchval(
                "SELECT COUNT(*) FROM messages WHERE conversation_id = $1::uuid",
                conv_id,
            )
    return _run_with_fresh_pool(_q)


# ─────────────────────────────────────────────────────────────────────────────
# Happy path and cascade
# ─────────────────────────────────────────────────────────────────────────────


class TestDeleteConversation:

    def test_delete_owned_conversation_returns_204(self, client):
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "To be deleted")

        response = client.delete(f"/api/conversation/{conv_id}")

        assert response.status_code == 204

    def test_204_response_body_is_empty(self, client):
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Empty body check")

        response = client.delete(f"/api/conversation/{conv_id}")

        assert response.status_code == 204
        assert len(response.content) == 0

    def test_delete_removes_conversation_from_get_history(self, client):
        """After successful delete, GET on the same ID returns 404."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Delete then get")

        delete_resp = client.delete(f"/api/conversation/{conv_id}")
        assert delete_resp.status_code == 204

        get_resp = client.get(f"/api/conversation/{conv_id}")
        assert get_resp.status_code == 404

    def test_delete_removes_conversation_from_list(self, client):
        """After successful delete, the conversation is absent from GET /api/conversations."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Delete then list")

        delete_resp = client.delete(f"/api/conversation/{conv_id}")
        assert delete_resp.status_code == 204

        list_resp = client.get("/api/conversations")
        assert list_resp.status_code == 200
        ids = [c["conversation_id"] for c in list_resp.json()["conversations"]]
        assert conv_id not in ids

    def test_nonexistent_conversation_returns_404(self, client):
        response = client.delete("/api/conversation/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 404

    def test_404_error_uses_error_field_not_detail(self, client):
        """404 uses {"error": ...} shape from the custom HTTPException handler."""
        response = client.delete("/api/conversation/00000000-0000-0000-0000-000000000001")
        data = response.json()
        assert "error" in data
        assert "detail" not in data

    def test_invalid_uuid_format_returns_400(self, client):
        response = client.delete("/api/conversation/not_a_valid_id")
        assert response.status_code == 400

    def test_400_error_uses_error_field_not_detail(self, client):
        """400 uses {"error": ...} shape from the custom HTTPException handler."""
        response = client.delete("/api/conversation/not_a_valid_id")
        data = response.json()
        assert "error" in data
        assert "detail" not in data

    def test_non_uuid_format_returns_400(self, client):
        response = client.delete("/api/conversation/conv_ABC123xyz012")
        assert response.status_code == 400

    def test_second_delete_returns_404(self, client):
        """DELETE is not idempotent — a second request on the same ID returns 404."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Double delete")

        first = client.delete(f"/api/conversation/{conv_id}")
        assert first.status_code == 204

        second = client.delete(f"/api/conversation/{conv_id}")
        assert second.status_code == 404

    def test_cascade_deletes_messages(self, client):
        """Deleting a conversation removes its messages from the messages table."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Cascade check")

        assert _count_messages_for_conv(app, conv_id) == 1

        response = client.delete(f"/api/conversation/{conv_id}")
        assert response.status_code == 204

        assert _count_messages_for_conv(app, conv_id) == 0


# ─────────────────────────────────────────────────────────────────────────────
# Ownership enforcement
# ─────────────────────────────────────────────────────────────────────────────


class TestDeleteConversationOwnership:

    def test_cross_user_delete_returns_404_not_403(self, client):
        """User B attempting to delete User A's conversation receives 404, not 403.

        Non-enumerating semantics: the response must be indistinguishable from
        a missing conversation so callers cannot probe for valid IDs.
        """
        from auth import UserPrincipal, get_current_user
        from main import app

        conv_id = _seed_conversation(app, _USER_A_SUB, "User A private conversation")

        user_b = UserPrincipal(sub=_USER_B_SUB)
        app.dependency_overrides[get_current_user] = lambda: user_b
        try:
            with TestClient(app) as user_b_client:
                response = user_b_client.delete(f"/api/conversation/{conv_id}")
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 404

    def test_cross_user_delete_does_not_actually_delete(self, client):
        """A failed cross-user delete must leave the conversation intact."""
        from auth import UserPrincipal, get_current_user
        from main import app

        conv_id = _seed_conversation(app, _USER_A_SUB, "Survivor")

        # Temporarily override auth to User B using the existing client (avoids
        # creating a new TestClient, which would restart the lifespan and close
        # the DB pool that the outer 'client' fixture is using).
        prior_override = app.dependency_overrides.get(get_current_user)
        user_b = UserPrincipal(sub=_USER_B_SUB)
        app.dependency_overrides[get_current_user] = lambda: user_b
        try:
            delete_resp = client.delete(f"/api/conversation/{conv_id}")
        finally:
            if prior_override is not None:
                app.dependency_overrides[get_current_user] = prior_override
            else:
                app.dependency_overrides.pop(get_current_user, None)

        assert delete_resp.status_code == 404

        # User A can still access their conversation
        get_resp = client.get(f"/api/conversation/{conv_id}")
        assert get_resp.status_code == 200

    def test_404_body_does_not_leak_ownership_info(self, client):
        """Cross-user 404 must not contain forbidden/not authorized language."""
        from auth import UserPrincipal, get_current_user
        from main import app

        conv_id = _seed_conversation(app, _USER_A_SUB, "Ownership leak check")

        user_b = UserPrincipal(sub=_USER_B_SUB)
        app.dependency_overrides[get_current_user] = lambda: user_b
        try:
            with TestClient(app) as user_b_client:
                response = user_b_client.delete(f"/api/conversation/{conv_id}")
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        body = response.json()
        assert "error" in body
        assert "forbidden" not in body["error"].lower()
        assert "not authorized" not in body["error"].lower()
        assert "403" not in str(body)


# ─────────────────────────────────────────────────────────────────────────────
# Authentication
# ─────────────────────────────────────────────────────────────────────────────


class TestDeleteConversationAuth:

    def test_requires_authentication_no_header(self, auth_client):
        """Request with no Authorization header returns 401."""
        response = auth_client.delete(
            "/api/conversation/00000000-0000-0000-0000-000000000001"
        )
        assert response.status_code == 401

    def test_requires_authentication_invalid_token(self, auth_client):
        """Request with an invalid Bearer token returns 401."""
        response = auth_client.delete(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 401

    def test_401_response_has_error_field_not_detail(self, auth_client):
        """401 response uses the spec's {"error": "..."} shape."""
        response = auth_client.delete(
            "/api/conversation/00000000-0000-0000-0000-000000000001"
        )
        data = response.json()
        assert "error" in data
        assert "detail" not in data
