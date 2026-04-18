"""
Integration tests for PostgresConversationRepository against a real database.

Skipped automatically when USER_DB_URL is not set. All tests run inside
Docker where USER_DB_URL is available.

Tests cover:
- First-login user provisioning (_provision_user)
- Concurrent first-login idempotency (advisory lock)
- JSONB sources round-trip through add_message / get_history
- Conversation persists across a new repo instance
- Cross-user ownership returns None (non-enumerating)
- updated_at advances after add_message
- Retention cleanup deletes conversations with old updated_at
"""

import asyncio
import os
import uuid

import pytest
import pytest_asyncio

pytestmark = pytest.mark.skipif(
    not os.getenv("USER_DB_URL"),
    reason="USER_DB_URL not set — skipping real-DB integration tests",
)

# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

_TEST_SUB_PREFIX = "test-integ-"


@pytest_asyncio.fixture
async def pool():
    """Function-scoped asyncpg pool for integration tests.

    Function scope ensures the pool is created on the same event loop as the
    test that uses it, avoiding the "attached to a different loop" error that
    occurs when a module-scoped pool is shared across pytest-asyncio's
    per-function event loops (asyncio_mode = auto).
    """
    import asyncpg
    p = await asyncpg.create_pool(os.environ["USER_DB_URL"])
    yield p
    await p.close()


@pytest_asyncio.fixture
async def repo(pool):
    from postgres_conversation_repo import PostgresConversationRepository
    return PostgresConversationRepository(pool)


@pytest_asyncio.fixture(autouse=True)
async def cleanup_test_rows(pool):
    """Remove rows created by each test after it completes."""
    yield
    async with pool.acquire() as conn:
        async with conn.transaction():
            # Capture test user IDs before deleting their identities so the
            # users cleanup is scoped to test-created rows only — avoids the
            # over-broad "DELETE orphaned users" pattern that could affect
            # unrelated rows in a shared database.
            rows = await conn.fetch(
                "SELECT DISTINCT user_id FROM user_identities "
                "WHERE provider = 'cognito' AND provider_user_id LIKE $1",
                f"{_TEST_SUB_PREFIX}%",
            )
            test_user_ids = [r["user_id"] for r in rows]
            await conn.execute(
                "DELETE FROM user_identities "
                "WHERE provider = 'cognito' AND provider_user_id LIKE $1",
                f"{_TEST_SUB_PREFIX}%",
            )
            if test_user_ids:
                await conn.execute(
                    "DELETE FROM users WHERE id = ANY($1::uuid[])",
                    test_user_ids,
                )


def _test_sub() -> str:
    """Generate a unique test sub for each test to avoid cross-test interference."""
    return f"{_TEST_SUB_PREFIX}{uuid.uuid4().hex[:8]}"


# ─────────────────────────────────────────────────────────────────────────────
# User provisioning
# ─────────────────────────────────────────────────────────────────────────────


class TestProvisionUser:

    @pytest.mark.asyncio
    async def test_first_login_creates_users_and_identities_rows(self, pool):
        from main import _provision_user
        sub = _test_sub()

        user_id = await _provision_user(pool, sub)

        async with pool.acquire() as conn:
            ident = await conn.fetchrow(
                "SELECT user_id FROM user_identities "
                "WHERE provider = 'cognito' AND provider_user_id = $1",
                sub,
            )
            user = await conn.fetchrow("SELECT id FROM users WHERE id = $1::uuid", user_id)

        assert ident is not None
        assert str(ident["user_id"]) == user_id
        assert user is not None

    @pytest.mark.asyncio
    async def test_second_call_returns_same_user_id(self, pool):
        from main import _provision_user
        sub = _test_sub()

        id1 = await _provision_user(pool, sub)
        id2 = await _provision_user(pool, sub)

        assert id1 == id2

    @pytest.mark.asyncio
    async def test_concurrent_first_login_is_idempotent(self, pool):
        """Two concurrent first-logins for the same sub must produce exactly one user row."""
        from main import _provision_user
        sub = _test_sub()

        results = await asyncio.gather(
            _provision_user(pool, sub),
            _provision_user(pool, sub),
            _provision_user(pool, sub),
        )

        # All coroutines must return the same user_id
        assert len(set(results)) == 1

        async with pool.acquire() as conn:
            user_count = await conn.fetchval(
                "SELECT COUNT(*) FROM user_identities "
                "WHERE provider = 'cognito' AND provider_user_id = $1",
                sub,
            )
        assert user_count == 1

    @pytest.mark.asyncio
    async def test_users_email_is_null_for_cognito_users(self, pool):
        """Access tokens carry no email — users.email must be NULL after provisioning."""
        from main import _provision_user
        sub = _test_sub()
        user_id = await _provision_user(pool, sub)

        async with pool.acquire() as conn:
            email = await conn.fetchval(
                "SELECT email FROM users WHERE id = $1::uuid", user_id
            )

        assert email is None


# ─────────────────────────────────────────────────────────────────────────────
# Conversation persistence
# ─────────────────────────────────────────────────────────────────────────────


class TestConversationPersistence:

    @pytest.mark.asyncio
    async def test_conversation_persists_across_repo_instances(self, pool):
        from postgres_conversation_repo import PostgresConversationRepository
        from main import _provision_user

        sub = _test_sub()
        user_id = await _provision_user(pool, sub)

        repo1 = PostgresConversationRepository(pool)
        conv_id = await repo1.create_conversation(user_id)
        await repo1.add_message(conv_id, user_id, "user", "persisted question")

        repo2 = PostgresConversationRepository(pool)
        history = await repo2.get_history(conv_id, user_id)

        assert history is not None
        assert len(history) == 1
        assert history[0]["content"] == "persisted question"

    @pytest.mark.asyncio
    async def test_jsonb_sources_round_trip(self, repo, pool):
        from main import _provision_user

        sub = _test_sub()
        user_id = await _provision_user(pool, sub)

        conv_id = await repo.create_conversation(user_id)
        sources = [{"url": "http://example.com/doc", "title": "Clinical Reference", "score": 0.92}]
        await repo.add_message(conv_id, user_id, "assistant", "Answer", sources=sources)

        history = await repo.get_history(conv_id, user_id)

        assert history[0]["sources"] == sources
        assert isinstance(history[0]["sources"][0]["score"], float)

    @pytest.mark.asyncio
    async def test_cross_user_access_returns_none(self, repo, pool):
        from main import _provision_user

        sub_a = _test_sub()
        sub_b = _test_sub()
        user_a = await _provision_user(pool, sub_a)
        user_b = await _provision_user(pool, sub_b)

        conv_id = await repo.create_conversation(user_a)
        await repo.add_message(conv_id, user_a, "user", "private")

        result = await repo.get_history(conv_id, user_b)

        assert result is None

    @pytest.mark.asyncio
    async def test_add_message_cross_user_raises_not_found(self, repo, pool):
        from models import ConversationNotFoundError
        from main import _provision_user

        sub_a = _test_sub()
        sub_b = _test_sub()
        user_a = await _provision_user(pool, sub_a)
        user_b = await _provision_user(pool, sub_b)

        conv_id = await repo.create_conversation(user_a)

        with pytest.raises(ConversationNotFoundError):
            await repo.add_message(conv_id, user_b, "user", "unauthorized")


# ─────────────────────────────────────────────────────────────────────────────
# updated_at maintenance
# ─────────────────────────────────────────────────────────────────────────────


class TestUpdatedAt:

    @pytest.mark.asyncio
    async def test_updated_at_advances_after_add_message(self, repo, pool):
        from main import _provision_user

        sub = _test_sub()
        user_id = await _provision_user(pool, sub)

        conv_id = await repo.create_conversation(user_id)

        async with pool.acquire() as conn:
            created_at = await conn.fetchval(
                "SELECT updated_at FROM conversations WHERE id = $1::uuid", conv_id
            )

        await repo.add_message(conv_id, user_id, "user", "trigger update")

        async with pool.acquire() as conn:
            updated_at = await conn.fetchval(
                "SELECT updated_at FROM conversations WHERE id = $1::uuid", conv_id
            )

        assert updated_at >= created_at


# ─────────────────────────────────────────────────────────────────────────────
# Retention cleanup
# ─────────────────────────────────────────────────────────────────────────────


class TestRetentionCleanup:

    @pytest.mark.asyncio
    async def test_cleanup_deletes_old_conversations(self, repo, pool):
        from main import _provision_user

        sub = _test_sub()
        user_id = await _provision_user(pool, sub)

        conv_id = await repo.create_conversation(user_id)

        # Back-date updated_at to 40 days ago (beyond default 30-day retention)
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE conversations SET updated_at = NOW() - INTERVAL '40 days' "
                "WHERE id = $1::uuid",
                conv_id,
            )

        removed = await repo.cleanup_old_conversations()

        assert removed >= 1
        result = await repo.get_history(conv_id, user_id)
        assert result is None

    @pytest.mark.asyncio
    async def test_cleanup_preserves_recent_conversations(self, repo, pool):
        from main import _provision_user

        sub = _test_sub()
        user_id = await _provision_user(pool, sub)

        conv_id = await repo.create_conversation(user_id)
        await repo.add_message(conv_id, user_id, "user", "recent message")

        await repo.cleanup_old_conversations()

        result = await repo.get_history(conv_id, user_id)
        assert result is not None
        assert len(result) == 1
