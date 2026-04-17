"""
Unit tests for PostgresConversationRepository.

Uses a mocked asyncpg pool — no live database required.
Tests verify SQL correctness assumptions, JSONB serialization,
ownership enforcement, and retention cleanup.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models import ConversationNotFoundError
from postgres_conversation_repo import PostgresConversationRepository

# Canonical UUIDs used across tests
_CONV_UUID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
_USER_UUID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
_OTHER_USER_UUID = "11111111-2222-3333-4444-555555555555"


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _make_pool(fetchval=None, fetchrow=None, fetch=None, execute=None):
    """Build a minimal mock asyncpg pool with a faked acquire() context manager."""
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=fetchval)
    conn.fetchrow = AsyncMock(return_value=fetchrow)
    conn.fetch = AsyncMock(return_value=fetch or [])
    conn.execute = AsyncMock(return_value=execute)

    # conn.transaction() must return an async context manager, not a coroutine.
    # AsyncMock.__call__ returns a coroutine; use MagicMock with explicit
    # __aenter__/__aexit__ so "async with conn.transaction()" works.
    txn_cm = MagicMock()
    txn_cm.__aenter__ = AsyncMock(return_value=None)
    txn_cm.__aexit__ = AsyncMock(return_value=False)
    conn.transaction = MagicMock(return_value=txn_cm)

    pool = MagicMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn


# ─────────────────────────────────────────────────────────────────────────────
# create_conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestCreateConversation:

    @pytest.mark.asyncio
    async def test_returns_uuid_string_from_returning_clause(self):
        import uuid
        returned_uuid = uuid.UUID(_CONV_UUID)
        fake_row = {"id": returned_uuid}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        result = await repo.create_conversation(_USER_UUID)

        assert result == _CONV_UUID

    @pytest.mark.asyncio
    async def test_passes_user_id_as_uuid_cast(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.create_conversation(_USER_UUID)

        call_args = conn.fetchrow.call_args
        assert "$1::uuid" in call_args[0][0]
        assert call_args[0][1] == _USER_UUID


# ─────────────────────────────────────────────────────────────────────────────
# get_history
# ─────────────────────────────────────────────────────────────────────────────


class TestGetHistory:

    @pytest.mark.asyncio
    async def test_returns_none_when_ownership_check_returns_none(self):
        pool, conn = _make_pool()
        conn.fetchval = AsyncMock(return_value=None)  # Ownership check fails
        repo = PostgresConversationRepository(pool)

        result = await repo.get_history(_CONV_UUID, _USER_UUID)

        assert result is None

    @pytest.mark.asyncio
    async def test_returns_empty_list_when_owned_but_no_messages(self):
        import uuid
        pool, conn = _make_pool()
        conn.fetchval = AsyncMock(return_value=uuid.UUID(_CONV_UUID))  # Owned
        conn.fetch = AsyncMock(return_value=[])  # No messages
        repo = PostgresConversationRepository(pool)

        result = await repo.get_history(_CONV_UUID, _USER_UUID)

        assert result == []

    @pytest.mark.asyncio
    async def test_maps_rows_to_message_dicts(self):
        import uuid
        pool, conn = _make_pool()
        conn.fetchval = AsyncMock(return_value=uuid.UUID(_CONV_UUID))

        # asyncpg auto-deserializes JSONB — simulate with Python objects directly
        row1 = {"role": "user", "content": "hello", "sources": None}
        row2 = {"role": "assistant", "content": "hi there", "sources": [{"url": "x"}]}
        conn.fetch = AsyncMock(return_value=[row1, row2])
        repo = PostgresConversationRepository(pool)

        result = await repo.get_history(_CONV_UUID, _USER_UUID)

        assert len(result) == 2
        assert result[0] == {"role": "user", "content": "hello"}
        assert result[1] == {"role": "assistant", "content": "hi there", "sources": [{"url": "x"}]}

    @pytest.mark.asyncio
    async def test_skips_sources_key_when_null(self):
        """Messages with null sources must not include the 'sources' key."""
        import uuid
        pool, conn = _make_pool()
        conn.fetchval = AsyncMock(return_value=uuid.UUID(_CONV_UUID))
        conn.fetch = AsyncMock(return_value=[{"role": "user", "content": "q", "sources": None}])
        repo = PostgresConversationRepository(pool)

        result = await repo.get_history(_CONV_UUID, _USER_UUID)

        assert "sources" not in result[0]

    @pytest.mark.asyncio
    async def test_no_json_loads_on_sources(self):
        """asyncpg auto-deserializes JSONB — sources must NOT be json.loads'd again."""
        import uuid
        pool, conn = _make_pool()
        conn.fetchval = AsyncMock(return_value=uuid.UUID(_CONV_UUID))
        sources = [{"url": "http://example.com"}]
        # asyncpg returns Python object directly, not a JSON string
        conn.fetch = AsyncMock(return_value=[{"role": "user", "content": "q", "sources": sources}])
        repo = PostgresConversationRepository(pool)

        result = await repo.get_history(_CONV_UUID, _USER_UUID)

        assert result[0]["sources"] == [{"url": "http://example.com"}]
        assert isinstance(result[0]["sources"], list)  # Not a string


# ─────────────────────────────────────────────────────────────────────────────
# add_message
# ─────────────────────────────────────────────────────────────────────────────


class TestAddMessage:

    @pytest.mark.asyncio
    async def test_raises_value_error_for_invalid_role(self):
        pool, _ = _make_pool()
        repo = PostgresConversationRepository(pool)
        with pytest.raises(ValueError, match="Invalid role"):
            await repo.add_message(_CONV_UUID, _USER_UUID, "system", "hello")

    @pytest.mark.asyncio
    async def test_raises_value_error_for_empty_content(self):
        pool, _ = _make_pool()
        repo = PostgresConversationRepository(pool)
        with pytest.raises(ValueError, match="empty"):
            await repo.add_message(_CONV_UUID, _USER_UUID, "user", "   ")

    @pytest.mark.asyncio
    async def test_raises_conversation_not_found_when_insert_returns_no_row(self):
        pool, conn = _make_pool()
        conn.fetchrow = AsyncMock(return_value=None)  # WHERE EXISTS failed
        repo = PostgresConversationRepository(pool)

        with pytest.raises(ConversationNotFoundError):
            await repo.add_message(_CONV_UUID, _USER_UUID, "user", "hello")

    @pytest.mark.asyncio
    async def test_json_dumps_sources_before_passing_to_query(self):
        """Sources must be serialized via json.dumps() before the asyncpg call."""
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        sources = [{"url": "http://example.com", "title": "Doc"}]
        await repo.add_message(_CONV_UUID, _USER_UUID, "user", "hello", sources=sources)

        call_args = conn.fetchrow.call_args[0]
        # The sources argument passed to asyncpg must be a JSON string, not a Python object
        passed_sources = call_args[4]
        assert isinstance(passed_sources, str)
        assert json.loads(passed_sources) == sources

    @pytest.mark.asyncio
    async def test_none_sources_passed_as_none(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.add_message(_CONV_UUID, _USER_UUID, "user", "hello", sources=None)

        call_args = conn.fetchrow.call_args[0]
        passed_sources = call_args[4]
        assert passed_sources is None

    @pytest.mark.asyncio
    async def test_updated_at_is_set_after_successful_insert(self):
        """updated_at UPDATE must be issued after a successful INSERT."""
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.add_message(_CONV_UUID, _USER_UUID, "user", "hello")

        conn.execute.assert_called_once()
        update_sql = conn.execute.call_args[0][0]
        assert "updated_at" in update_sql.lower()
        assert "now()" in update_sql.lower()

    @pytest.mark.asyncio
    async def test_updated_at_not_called_when_insert_fails(self):
        """If the INSERT WHERE EXISTS returns no row, updated_at must NOT be updated."""
        pool, conn = _make_pool()
        conn.fetchrow = AsyncMock(return_value=None)
        repo = PostgresConversationRepository(pool)

        with pytest.raises(ConversationNotFoundError):
            await repo.add_message(_CONV_UUID, _USER_UUID, "user", "hello")

        conn.execute.assert_not_called()


# ─────────────────────────────────────────────────────────────────────────────
# cleanup_old_conversations
# ─────────────────────────────────────────────────────────────────────────────


class TestCleanupOldConversations:

    @pytest.mark.asyncio
    async def test_returns_count_of_deleted_rows(self):
        import uuid
        deleted_rows = [{"id": uuid.UUID(_CONV_UUID)}]
        pool, conn = _make_pool(fetch=deleted_rows)
        conn.fetch = AsyncMock(return_value=deleted_rows)
        repo = PostgresConversationRepository(pool)

        count = await repo.cleanup_old_conversations()

        assert count == 1

    @pytest.mark.asyncio
    async def test_returns_zero_when_nothing_deleted(self):
        pool, conn = _make_pool(fetch=[])
        conn.fetch = AsyncMock(return_value=[])
        repo = PostgresConversationRepository(pool)

        count = await repo.cleanup_old_conversations()

        assert count == 0

    @pytest.mark.asyncio
    async def test_retention_days_used_in_query(self):
        pool, conn = _make_pool(fetch=[])
        conn.fetch = AsyncMock(return_value=[])

        with patch.dict("os.environ", {"CONV_RETENTION_DAYS": "7"}):
            repo = PostgresConversationRepository(pool)

        await repo.cleanup_old_conversations()

        call_args = conn.fetch.call_args[0]
        # The retention_days param must be passed as an integer argument
        assert 7 in call_args

    @pytest.mark.asyncio
    async def test_default_retention_days_is_30(self):
        pool, conn = _make_pool(fetch=[])
        conn.fetch = AsyncMock(return_value=[])

        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("CONV_RETENTION_DAYS", None)
            repo = PostgresConversationRepository(pool)

        await repo.cleanup_old_conversations()

        call_args = conn.fetch.call_args[0]
        assert 30 in call_args


# ─────────────────────────────────────────────────────────────────────────────
# list_conversations
# ─────────────────────────────────────────────────────────────────────────────


class TestListConversations:

    @pytest.mark.asyncio
    async def test_returns_empty_list_when_no_conversations(self):
        pool, conn = _make_pool(fetch=[])
        conn.fetch = AsyncMock(return_value=[])
        repo = PostgresConversationRepository(pool)

        result = await repo.list_conversations(_USER_UUID)

        assert result == []

    @pytest.mark.asyncio
    async def test_passes_user_id_as_uuid_cast(self):
        pool, conn = _make_pool(fetch=[])
        conn.fetch = AsyncMock(return_value=[])
        repo = PostgresConversationRepository(pool)

        await repo.list_conversations(_USER_UUID)

        call_args = conn.fetch.call_args[0]
        assert "$1::uuid" in call_args[0]
        assert call_args[1] == _USER_UUID

    @pytest.mark.asyncio
    async def test_maps_rows_to_dicts(self):
        import uuid
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        fake_row = {
            "conversation_id": uuid.UUID(_CONV_UUID),
            "title": None,
            "created_at": now,
            "updated_at": now,
            "message_count": 3,
            "first_user_message": None,
        }
        pool, conn = _make_pool(fetch=[fake_row])
        conn.fetch = AsyncMock(return_value=[fake_row])
        repo = PostgresConversationRepository(pool)

        result = await repo.list_conversations(_USER_UUID)

        assert len(result) == 1
        item = result[0]
        assert item["conversation_id"] == _CONV_UUID   # str, not uuid.UUID
        assert item["title"] is None
        assert item["created_at"] == now
        assert item["updated_at"] == now
        assert item["message_count"] == 3

    @pytest.mark.asyncio
    async def test_conversation_id_is_str_not_uuid_object(self):
        """asyncpg returns UUID objects; list_conversations must convert to str."""
        import uuid
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        fake_row = {
            "conversation_id": uuid.UUID(_CONV_UUID),
            "title": None,
            "created_at": now,
            "updated_at": now,
            "message_count": 0,
            "first_user_message": None,
        }
        pool, conn = _make_pool(fetch=[fake_row])
        conn.fetch = AsyncMock(return_value=[fake_row])
        repo = PostgresConversationRepository(pool)

        result = await repo.list_conversations(_USER_UUID)

        assert isinstance(result[0]["conversation_id"], str)

    @pytest.mark.asyncio
    async def test_message_count_is_python_int(self):
        """COUNT(*) bigint from asyncpg must be coerced to Python int."""
        import uuid
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        fake_row = {
            "conversation_id": uuid.UUID(_CONV_UUID),
            "title": None,
            "created_at": now,
            "updated_at": now,
            "message_count": 5,
            "first_user_message": None,
        }
        pool, conn = _make_pool(fetch=[fake_row])
        conn.fetch = AsyncMock(return_value=[fake_row])
        repo = PostgresConversationRepository(pool)

        result = await repo.list_conversations(_USER_UUID)

        assert isinstance(result[0]["message_count"], int)
        assert result[0]["message_count"] == 5


# ─────────────────────────────────────────────────────────────────────────────
# delete_conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestDeleteConversation:

    @pytest.mark.asyncio
    async def test_returns_true_when_row_deleted(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        result = await repo.delete_conversation(_CONV_UUID, _USER_UUID)

        assert result is True

    @pytest.mark.asyncio
    async def test_returns_false_when_row_not_found(self):
        pool, conn = _make_pool(fetchrow=None)
        conn.fetchrow = AsyncMock(return_value=None)
        repo = PostgresConversationRepository(pool)

        result = await repo.delete_conversation(_CONV_UUID, _USER_UUID)

        assert result is False

    @pytest.mark.asyncio
    async def test_does_not_raise_when_row_not_found(self):
        """Non-enumerating: missing and cross-user both return False, never raise."""
        pool, conn = _make_pool(fetchrow=None)
        conn.fetchrow = AsyncMock(return_value=None)
        repo = PostgresConversationRepository(pool)

        result = await repo.delete_conversation(_CONV_UUID, _OTHER_USER_UUID)

        assert result is False

    @pytest.mark.asyncio
    async def test_sql_contains_delete_and_returning(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.delete_conversation(_CONV_UUID, _USER_UUID)

        sql = conn.fetchrow.call_args[0][0].upper()
        assert "DELETE" in sql
        assert "RETURNING" in sql

    @pytest.mark.asyncio
    async def test_sql_uses_uuid_cast_for_both_params(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.delete_conversation(_CONV_UUID, _USER_UUID)

        call_args = conn.fetchrow.call_args[0]
        assert "$1::uuid" in call_args[0]
        assert "$2::uuid" in call_args[0]
        assert call_args[1] == _CONV_UUID
        assert call_args[2] == _USER_UUID


class TestUpdateConversationTitle:

    @pytest.mark.asyncio
    async def test_returns_true_when_row_updated(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        result = await repo.update_conversation_title(_CONV_UUID, _USER_UUID, "New Title")

        assert result is True

    @pytest.mark.asyncio
    async def test_returns_false_when_conversation_not_found(self):
        pool, conn = _make_pool(fetchrow=None)
        conn.fetchrow = AsyncMock(return_value=None)
        repo = PostgresConversationRepository(pool)

        result = await repo.update_conversation_title(_CONV_UUID, _USER_UUID, "New Title")

        assert result is False

    @pytest.mark.asyncio
    async def test_returns_false_for_different_user(self):
        """Non-enumerating: cross-user update returns False, same as missing."""
        pool, conn = _make_pool(fetchrow=None)
        conn.fetchrow = AsyncMock(return_value=None)
        repo = PostgresConversationRepository(pool)

        result = await repo.update_conversation_title(_CONV_UUID, _OTHER_USER_UUID, "New Title")

        assert result is False

    @pytest.mark.asyncio
    async def test_sql_contains_update_and_returning(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.update_conversation_title(_CONV_UUID, _USER_UUID, "New Title")

        sql = conn.fetchrow.call_args[0][0].upper()
        assert "UPDATE" in sql
        assert "RETURNING" in sql

    @pytest.mark.asyncio
    async def test_sql_uses_uuid_cast_and_correct_param_order(self):
        import uuid
        fake_row = {"id": uuid.UUID(_CONV_UUID)}
        pool, conn = _make_pool(fetchrow=fake_row)
        conn.fetchrow = AsyncMock(return_value=fake_row)
        repo = PostgresConversationRepository(pool)

        await repo.update_conversation_title(_CONV_UUID, _USER_UUID, "My Title")

        call_args = conn.fetchrow.call_args[0]
        assert "$2::uuid" in call_args[0]
        assert "$3::uuid" in call_args[0]
        assert call_args[1] == "My Title"
        assert call_args[2] == _CONV_UUID
        assert call_args[3] == _USER_UUID
