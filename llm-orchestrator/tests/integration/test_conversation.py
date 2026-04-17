"""Integration tests for GET /api/conversation/{conversation_id}."""

import asyncio
import os

import asyncpg
from fastapi.testclient import TestClient


# User A is the sub injected by the conftest 'client' fixture
_USER_A_SUB = "test-sub-abc123"
_USER_B_SUB = "test-sub-user-b"

_DB_URL = os.environ.get("USER_DB_URL", "postgresql://dev:devpass@database:5432/user_data")


def _run_with_fresh_pool(coro_fn):
    """Run an async function that receives a fresh asyncpg pool.

    Creates its own event loop and asyncpg pool so it is never bound to the
    TestClient's internal loop. Safe to call from any sync test helper.
    """
    async def _run():
        pool = await asyncpg.create_pool(_DB_URL)
        try:
            return await coro_fn(pool)
        finally:
            await pool.close()

    return asyncio.run(_run())


def _seed_conversation(app, cognito_sub: str, content: str) -> str:
    """Synchronously provision a user and create a conversation via the repo.

    Resolves the internal users.id for cognito_sub (JIT-provisioning on first
    call) before seeding, so the repo receives a valid UUID as user_id.

    Uses a fresh asyncpg pool so it is not bound to the TestClient's event loop.
    """
    async def _create(pool):
        from main import _provision_user
        from postgres_conversation_repo import PostgresConversationRepository
        repo = PostgresConversationRepository(pool)
        user_id = await _provision_user(pool, cognito_sub)
        conv_id = await repo.create_conversation(user_id)
        await repo.add_message(conv_id, user_id, "user", content)
        return conv_id

    return _run_with_fresh_pool(_create)


class TestGetConversation:

    def test_valid_format_nonexistent_returns_404(self, client):
        response = client.get("/api/conversation/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 404

    def test_invalid_format_returns_400(self, client):
        response = client.get("/api/conversation/not_a_valid_id")
        assert response.status_code == 400

    def test_non_uuid_format_returns_400(self, client):
        response = client.get("/api/conversation/conv_ABC123xyz012")
        assert response.status_code == 400

    def test_existing_conversation_returns_200_with_schema(self, client):
        """Seed state via the repository, then verify the HTTP response shape."""
        from main import app

        conv_id = _seed_conversation(app, _USER_A_SUB, "Test question")

        response = client.get(f"/api/conversation/{conv_id}")
        assert response.status_code == 200

        data = response.json()
        assert data["conversation_id"] == conv_id
        assert data["message_count"] == 1
        assert data["messages"][0]["role"] == "user"
        assert data["messages"][0]["content"] == "Test question"

    def test_404_response_has_error_field(self, client):
        """Error responses use the spec's 'error' key."""
        data = client.get("/api/conversation/00000000-0000-0000-0000-000000000001").json()
        assert "error" in data


class TestConversationOwnership:
    """Ownership enforcement: one user cannot read another's conversation history."""

    def test_cross_user_access_returns_404_not_403(self, client):
        """User B accessing User A's conversation receives 404, not 403.

        Non-enumerating semantics: the response must be indistinguishable
        from a missing conversation so callers cannot probe for valid IDs.
        """
        from auth import UserPrincipal, get_current_user
        from main import app

        # Seed a conversation owned by User A
        conv_id = _seed_conversation(app, _USER_A_SUB, "Private content")

        # Override get_current_user to return User B and send the request
        user_b = UserPrincipal(sub=_USER_B_SUB)
        app.dependency_overrides[get_current_user] = lambda: user_b
        try:
            with TestClient(app) as user_b_client:
                response = user_b_client.get(f"/api/conversation/{conv_id}")
        finally:
            # Remove the User B override. The conftest 'client' fixture re-installs
            # the User A override for any subsequent test that requests it.
            app.dependency_overrides.pop(get_current_user, None)

        assert response.status_code == 404
        body = response.json()
        assert "error" in body
        # Must not leak ownership information — no 403 or "forbidden" language
        assert "forbidden" not in body["error"].lower()
        assert "403" not in str(body)
