"""Integration tests for PATCH /api/conversation/{conversation_id}."""

from fastapi.testclient import TestClient

from .test_conversation import _seed_conversation, _run_with_fresh_pool

_USER_A_SUB = "test-sub-abc123"   # matches conftest 'client' fixture
_USER_B_SUB = "test-sub-user-b"


# ─────────────────────────────────────────────────────────────────────────────
# Happy path
# ─────────────────────────────────────────────────────────────────────────────


class TestUpdateConversationTitle:

    def test_update_owned_conversation_returns_204(self, client):
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Original message")

        response = client.patch(
            f"/api/conversation/{conv_id}",
            json={"title": "New Title"},
        )

        assert response.status_code == 204

    def test_204_response_body_is_empty(self, client):
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Body check")

        response = client.patch(
            f"/api/conversation/{conv_id}",
            json={"title": "New Title"},
        )

        assert response.status_code == 204
        assert len(response.content) == 0

    def test_update_persists_in_list(self, client):
        """After successful update, GET /api/conversations reflects the new title."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Persist check")

        patch_resp = client.patch(
            f"/api/conversation/{conv_id}",
            json={"title": "Persisted Title"},
        )
        assert patch_resp.status_code == 204

        list_resp = client.get("/api/conversations")
        assert list_resp.status_code == 200
        titles = {c["conversation_id"]: c["title"] for c in list_resp.json()["conversations"]}
        assert titles.get(conv_id) == "Persisted Title"

    def test_nonexistent_conversation_returns_404(self, client):
        response = client.patch(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            json={"title": "Won't work"},
        )
        assert response.status_code == 404

    def test_404_error_uses_error_field_not_detail(self, client):
        """404 uses {"error": ...} shape from the custom HTTPException handler."""
        response = client.patch(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            json={"title": "Won't work"},
        )
        data = response.json()
        assert "error" in data
        assert "detail" not in data

    def test_invalid_uuid_format_returns_400(self, client):
        response = client.patch(
            "/api/conversation/not_a_valid_id",
            json={"title": "Won't work"},
        )
        assert response.status_code == 400

    def test_400_error_uses_error_field_not_detail(self, client):
        response = client.patch(
            "/api/conversation/not_a_valid_id",
            json={"title": "Won't work"},
        )
        data = response.json()
        assert "error" in data
        assert "detail" not in data

    def test_empty_title_returns_422(self, client):
        """Pydantic min_length=1 rejects an empty string; returns 422."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Empty title check")

        response = client.patch(
            f"/api/conversation/{conv_id}",
            json={"title": ""},
        )
        assert response.status_code == 422

    def test_title_exceeding_200_chars_returns_422(self, client):
        """Pydantic max_length=200 rejects oversized titles; returns 422."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Long title check")

        response = client.patch(
            f"/api/conversation/{conv_id}",
            json={"title": "x" * 201},
        )
        assert response.status_code == 422

    def test_missing_title_field_returns_422(self, client):
        """Request body without 'title' field fails Pydantic validation; returns 422."""
        from main import app
        conv_id = _seed_conversation(app, _USER_A_SUB, "Missing field check")

        response = client.patch(
            f"/api/conversation/{conv_id}",
            json={},
        )
        assert response.status_code == 422


# ─────────────────────────────────────────────────────────────────────────────
# Ownership enforcement
# ─────────────────────────────────────────────────────────────────────────────


class TestUpdateConversationOwnership:

    def test_cross_user_update_returns_404_not_403(self, client):
        """User B attempting to update User A's conversation receives 404, not 403.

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
                response = user_b_client.patch(
                    f"/api/conversation/{conv_id}",
                    json={"title": "Hijack"},
                )
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 404

    def test_404_body_does_not_leak_ownership_info(self, client):
        """Cross-user 404 must not contain forbidden/not authorized language."""
        from auth import UserPrincipal, get_current_user
        from main import app

        conv_id = _seed_conversation(app, _USER_A_SUB, "Ownership leak check")

        user_b = UserPrincipal(sub=_USER_B_SUB)
        app.dependency_overrides[get_current_user] = lambda: user_b
        try:
            with TestClient(app) as user_b_client:
                response = user_b_client.patch(
                    f"/api/conversation/{conv_id}",
                    json={"title": "Hijack"},
                )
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


class TestUpdateConversationAuth:

    def test_requires_authentication_no_header(self, auth_client):
        """Request with no Authorization header returns 401."""
        response = auth_client.patch(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            json={"title": "New Title"},
        )
        assert response.status_code == 401

    def test_requires_authentication_invalid_token(self, auth_client):
        """Request with an invalid Bearer token returns 401."""
        response = auth_client.patch(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            headers={"Authorization": "Bearer invalid-token"},
            json={"title": "New Title"},
        )
        assert response.status_code == 401

    def test_401_response_has_error_field_not_detail(self, auth_client):
        """401 response uses the spec's {"error": "..."} shape."""
        response = auth_client.patch(
            "/api/conversation/00000000-0000-0000-0000-000000000001",
            json={"title": "New Title"},
        )
        data = response.json()
        assert "error" in data
        assert "detail" not in data
