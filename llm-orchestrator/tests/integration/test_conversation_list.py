"""Integration tests for GET /api/conversations."""

import time

from fastapi.testclient import TestClient

from .test_conversation import _seed_conversation, _run_with_fresh_pool

_USER_A_SUB = "test-sub-abc123"   # matches conftest 'client' fixture
_USER_B_SUB = "test-sub-user-b"


def _create_empty_conversation(app, cognito_sub: str) -> str:
    """Create a conversation with no messages and return its ID."""
    async def _create(pool):
        from main import _provision_user
        from postgres_conversation_repo import PostgresConversationRepository
        repo = PostgresConversationRepository(pool)
        user_id = await _provision_user(pool, cognito_sub)
        return await repo.create_conversation(user_id)

    return _run_with_fresh_pool(_create)


def _seed_conversation_with_two_messages(app, cognito_sub: str) -> str:
    """Create a conversation with a user + assistant message pair."""
    async def _create(pool):
        from main import _provision_user
        from postgres_conversation_repo import PostgresConversationRepository
        repo = PostgresConversationRepository(pool)
        user_id = await _provision_user(pool, cognito_sub)
        conv_id = await repo.create_conversation(user_id)
        await repo.add_message(conv_id, user_id, "user", "Question")
        await repo.add_message(conv_id, user_id, "assistant", "Answer")
        return conv_id

    return _run_with_fresh_pool(_create)


def _seed_and_add_message(app, cognito_sub: str) -> str:
    """Create a conversation and add one message; returns the conv_id.

    Used in the sort test to guarantee a distinct updated_at value by
    triggering the UPDATE SET updated_at = NOW() path in add_message.
    A brief sleep before the DB call ensures the clock has advanced past
    any prior conversation's updated_at even on fast hardware.
    """
    time.sleep(0.05)

    async def _create(pool):
        from main import _provision_user
        from postgres_conversation_repo import PostgresConversationRepository
        repo = PostgresConversationRepository(pool)
        user_id = await _provision_user(pool, cognito_sub)
        conv_id = await repo.create_conversation(user_id)
        await repo.add_message(conv_id, user_id, "user", "Newer question")
        return conv_id

    return _run_with_fresh_pool(_create)


class TestListConversations:

    def test_empty_list_returns_200(self, client):
        """An authenticated user with no conversations gets 200 with an empty list.

        This test creates a fresh user sub that has no prior conversations.
        It uses a dedicated sub so it does not accumulate conversations from
        other tests in the session.
        """
        from auth import UserPrincipal, get_current_user
        from main import app

        fresh_sub = "test-sub-list-empty"
        user_principal = UserPrincipal(sub=fresh_sub)
        app.dependency_overrides[get_current_user] = lambda: user_principal
        try:
            with TestClient(app) as c:
                response = c.get("/api/conversations")
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 0
        assert data["conversations"] == []

    def test_returns_owned_conversations(self, client):
        """Seeded conversations appear in the list."""
        from main import app
        _seed_conversation(app, _USER_A_SUB, "First question")
        _seed_conversation(app, _USER_A_SUB, "Second question")

        response = client.get("/api/conversations")
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == len(data["conversations"])
        assert data["count"] >= 2

    def test_response_schema(self, client):
        """Each item has the required fields with correct types."""
        from main import app
        _seed_conversation(app, _USER_A_SUB, "Schema test")

        response = client.get("/api/conversations")
        assert response.status_code == 200
        convs = response.json()["conversations"]
        assert len(convs) >= 1

        item = convs[0]
        assert "conversation_id" in item
        assert "title" in item
        assert "created_at" in item
        assert "updated_at" in item
        assert "message_count" in item
        assert isinstance(item["message_count"], int)

    def test_null_title_present_in_response(self, client):
        """title is always present in JSON, returns null (not omitted)."""
        from main import app
        _seed_conversation(app, _USER_A_SUB, "Title test")

        response = client.get("/api/conversations")
        assert response.status_code == 200
        convs = response.json()["conversations"]
        assert len(convs) >= 1

        # The key must be present — even when the value is None/null
        for conv in convs:
            assert "title" in conv
            assert conv["title"] is None

    def test_zero_message_conversation(self, client):
        """A newly created conversation with no messages appears with message_count == 0."""
        from main import app
        conv_id = _create_empty_conversation(app, _USER_A_SUB)

        response = client.get("/api/conversations")
        assert response.status_code == 200
        convs = response.json()["conversations"]

        match = next((c for c in convs if c["conversation_id"] == conv_id), None)
        assert match is not None, "New conversation should appear in list"
        assert match["message_count"] == 0

    def test_message_count_is_correct(self, client):
        """message_count reflects the actual number of messages stored."""
        from main import app
        conv_id = _seed_conversation_with_two_messages(app, _USER_A_SUB)

        response = client.get("/api/conversations")
        assert response.status_code == 200
        convs = response.json()["conversations"]

        match = next((c for c in convs if c["conversation_id"] == conv_id), None)
        assert match is not None
        assert match["message_count"] == 2

    def test_sorted_by_updated_at_desc(self, client):
        """Most recently active conversation appears first in the list.

        Uses a dedicated sub so only the two seeded conversations appear in the
        response, making the ordering assertion fully deterministic. Seeds an
        older conversation first, then a newer one by calling add_message on it
        (which updates updated_at). The 50 ms sleep in _seed_and_add_message
        ensures the second NOW() call is strictly later on all hardware.
        """
        from auth import UserPrincipal, get_current_user
        from main import app

        sort_sub = "test-sub-sort-order"
        user = UserPrincipal(sub=sort_sub)
        app.dependency_overrides[get_current_user] = lambda: user
        try:
            id_older = _seed_conversation(app, sort_sub, "Older conversation")
            id_newer = _seed_and_add_message(app, sort_sub)
            with TestClient(app) as c:
                response = c.get("/api/conversations")
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 200
        ids = [c["conversation_id"] for c in response.json()["conversations"]]

        assert id_older in ids
        assert id_newer in ids
        assert ids.index(id_newer) < ids.index(id_older)

    def test_requires_authentication_no_header(self, auth_client):
        """Request with no Authorization header returns 401."""
        response = auth_client.get("/api/conversations")
        assert response.status_code == 401

    def test_requires_authentication_invalid_token(self, auth_client):
        """Request with an invalid Bearer token returns 401."""
        response = auth_client.get(
            "/api/conversations",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 401

    def test_401_response_has_error_field(self, auth_client):
        """401 response uses the spec's {"error": "..."} shape."""
        response = auth_client.get("/api/conversations")
        assert response.status_code == 401
        body = response.json()
        assert "error" in body
        assert "detail" not in body


class TestListConversationsOwnership:
    """User isolation: each user's listing contains only their own conversations."""

    def test_does_not_return_other_users_conversations(self, client):
        """User A's list must not include a conversation owned by User B."""
        from main import app
        conv_b_id = _seed_conversation(app, _USER_B_SUB, "User B private question")

        response = client.get("/api/conversations")
        assert response.status_code == 200
        ids = [c["conversation_id"] for c in response.json()["conversations"]]
        assert conv_b_id not in ids

    def test_each_user_sees_only_own_conversations(self, client):
        """Two users each see exactly their own conversations."""
        from auth import UserPrincipal, get_current_user
        from main import app

        conv_a_id = _seed_conversation(app, _USER_A_SUB, "User A question")
        conv_b_id = _seed_conversation(app, _USER_B_SUB, "User B question")

        # User A (default client fixture)
        resp_a = client.get("/api/conversations")
        ids_a = [c["conversation_id"] for c in resp_a.json()["conversations"]]
        assert conv_a_id in ids_a
        assert conv_b_id not in ids_a

        # User B
        user_b = UserPrincipal(sub=_USER_B_SUB)
        app.dependency_overrides[get_current_user] = lambda: user_b
        try:
            with TestClient(app) as user_b_client:
                resp_b = user_b_client.get("/api/conversations")
        finally:
            app.dependency_overrides.pop(get_current_user, None)

        ids_b = [c["conversation_id"] for c in resp_b.json()["conversations"]]
        assert conv_b_id in ids_b
        assert conv_a_id not in ids_b
