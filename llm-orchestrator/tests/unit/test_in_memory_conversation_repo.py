"""
Unit tests for InMemoryConversationRepository.

Tests cover ownership enforcement, delegation to ConversationManager,
cleanup synchronisation between _owner_map and CM, and TOCTOU resilience.
"""

import re
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from repositories.base import ConversationNotFoundError
from repositories.in_memory import InMemoryConversationRepository

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

_CONV_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)

USER_A = "user-sub-aaa"
USER_B = "user-sub-bbb"


# ─────────────────────────────────────────────────────────────────────────────
# create_conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestCreateConversation:

    @pytest.mark.asyncio
    async def test_returns_uuid_format_id(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        assert _CONV_ID_RE.match(conv_id), f"Unexpected ID format: {conv_id}"

    @pytest.mark.asyncio
    async def test_two_calls_return_different_ids(self):
        repo = InMemoryConversationRepository()
        id1 = await repo.create_conversation(USER_A)
        id2 = await repo.create_conversation(USER_A)
        assert id1 != id2

    @pytest.mark.asyncio
    async def test_owner_can_get_history(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        history = await repo.get_history(conv_id, USER_A)
        assert history == []

    @pytest.mark.asyncio
    async def test_different_user_gets_none(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        result = await repo.get_history(conv_id, USER_B)
        assert result is None


# ─────────────────────────────────────────────────────────────────────────────
# get_history — own conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestGetHistoryOwnConversation:

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_new_conversation(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        assert await repo.get_history(conv_id, USER_A) == []

    @pytest.mark.asyncio
    async def test_returns_messages_after_add_message(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "hello")
        history = await repo.get_history(conv_id, USER_A)
        assert len(history) == 1
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "hello"

    @pytest.mark.asyncio
    async def test_returns_copy_not_reference(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "hello")
        history1 = await repo.get_history(conv_id, USER_A)
        history1.clear()
        history2 = await repo.get_history(conv_id, USER_A)
        assert len(history2) == 1, "Mutating returned list must not affect the store"


# ─────────────────────────────────────────────────────────────────────────────
# get_history — access control
# ─────────────────────────────────────────────────────────────────────────────


class TestGetHistoryAccessControl:

    @pytest.mark.asyncio
    async def test_different_user_returns_none(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "secret")
        result = await repo.get_history(conv_id, USER_B)
        assert result is None

    @pytest.mark.asyncio
    async def test_nonexistent_id_returns_none(self):
        repo = InMemoryConversationRepository()
        result = await repo.get_history("conv_nonexistent1", USER_A)
        assert result is None

    @pytest.mark.asyncio
    async def test_cross_user_and_nonexistent_indistinguishable(self):
        """Non-enumerating: both cases return None, not different values."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        cross_user_result = await repo.get_history(conv_id, USER_B)
        missing_result = await repo.get_history("conv_doesnotexist", USER_B)
        assert cross_user_result is None
        assert missing_result is None


# ─────────────────────────────────────────────────────────────────────────────
# add_message — own conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestAddMessageOwnConversation:

    @pytest.mark.asyncio
    async def test_message_appears_in_history(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "hi there")
        history = await repo.get_history(conv_id, USER_A)
        assert history[0]["content"] == "hi there"

    @pytest.mark.asyncio
    async def test_empty_content_raises_value_error_not_not_found(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        with pytest.raises(ValueError):
            await repo.add_message(conv_id, USER_A, "user", "   ")

    @pytest.mark.asyncio
    async def test_invalid_role_raises_value_error_not_not_found(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        with pytest.raises(ValueError):
            await repo.add_message(conv_id, USER_A, "system", "hello")

    @pytest.mark.asyncio
    async def test_validation_errors_are_not_conversation_not_found(self):
        """ValueError (validation) and ConversationNotFoundError must be distinct."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        with pytest.raises(ValueError) as exc_info:
            await repo.add_message(conv_id, USER_A, "user", "")
        assert not isinstance(exc_info.value, ConversationNotFoundError)


# ─────────────────────────────────────────────────────────────────────────────
# add_message — access control
# ─────────────────────────────────────────────────────────────────────────────


class TestAddMessageAccessControl:

    @pytest.mark.asyncio
    async def test_nonexistent_conv_raises_conversation_not_found(self):
        repo = InMemoryConversationRepository()
        with pytest.raises(ConversationNotFoundError):
            await repo.add_message("conv_nonexistent1", USER_A, "user", "hi")

    @pytest.mark.asyncio
    async def test_other_users_conv_raises_conversation_not_found(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        with pytest.raises(ConversationNotFoundError):
            await repo.add_message(conv_id, USER_B, "user", "hi")

    @pytest.mark.asyncio
    async def test_cross_user_and_nonexistent_indistinguishable(self):
        """Non-enumerating: both raise the same exception type."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        with pytest.raises(ConversationNotFoundError):
            await repo.add_message(conv_id, USER_B, "user", "hi")
        with pytest.raises(ConversationNotFoundError):
            await repo.add_message("conv_doesnotexist", USER_A, "user", "hi")


# ─────────────────────────────────────────────────────────────────────────────
# cleanup_old_conversations
# ─────────────────────────────────────────────────────────────────────────────


class TestCleanupOldConversations:

    @pytest.mark.asyncio
    async def test_returns_zero_when_nothing_expired(self):
        repo = InMemoryConversationRepository()
        await repo.create_conversation(USER_A)
        assert await repo.cleanup_old_conversations() == 0

    @pytest.mark.asyncio
    async def test_removes_expired_conversation_from_owner_map(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        # Force expiry by back-dating last_accessed in the underlying CM
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        repo._cm._conversations[conv_id]["last_accessed"] = old_time

        removed = await repo.cleanup_old_conversations()
        assert removed == 1
        # Owner_map entry purged: get_history must return None
        assert await repo.get_history(conv_id, USER_A) is None

    @pytest.mark.asyncio
    async def test_preserves_recent_conversations(self):
        repo = InMemoryConversationRepository()
        fresh_id = await repo.create_conversation(USER_A)
        stale_id = await repo.create_conversation(USER_B)
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        repo._cm._conversations[stale_id]["last_accessed"] = old_time

        await repo.cleanup_old_conversations()
        assert await repo.get_history(fresh_id, USER_A) == []

    @pytest.mark.asyncio
    async def test_returns_correct_removal_count(self):
        repo = InMemoryConversationRepository()
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        for _ in range(3):
            conv_id = await repo.create_conversation(USER_A)
            repo._cm._conversations[conv_id]["last_accessed"] = old_time

        assert await repo.cleanup_old_conversations() == 3

    @pytest.mark.asyncio
    async def test_add_message_to_expired_conv_raises_not_found(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        repo._cm._conversations[conv_id]["last_accessed"] = old_time
        await repo.cleanup_old_conversations()

        with pytest.raises(ConversationNotFoundError):
            await repo.add_message(conv_id, USER_A, "user", "late message")


# ─────────────────────────────────────────────────────────────────────────────
# TOCTOU resilience
# ─────────────────────────────────────────────────────────────────────────────


class TestTOCTOUResilientGetHistory:
    """
    If cleanup runs between the owner_map check and the CM get_history call
    (possible when running in the asyncio event loop), get_history must return
    None rather than propagating a ValueError.
    """

    @pytest.mark.asyncio
    async def test_returns_none_when_cm_evicts_between_checks(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        # Simulate CM evicting the conversation after owner_map check
        with patch.object(
            repo._cm, "get_history", side_effect=ValueError("Conversation not found")
        ):
            result = await repo.get_history(conv_id, USER_A)
        assert result is None


class TestTOCTOUResilientAddMessage:
    """
    If cleanup evicts a conversation between the owner_map check and the CM
    add_message call, add_message must raise ConversationNotFoundError rather
    than propagating a raw ValueError or returning silently.
    """

    @pytest.mark.asyncio
    async def test_raises_conversation_not_found_when_cm_evicts_between_checks(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        # Simulate CM evicting the conversation after the owner_map check passes
        with patch.object(
            repo._cm,
            "add_message",
            side_effect=ValueError(f"Conversation {conv_id!r} not found"),
        ):
            with pytest.raises(ConversationNotFoundError):
                await repo.add_message(conv_id, USER_A, "user", "late message")

    @pytest.mark.asyncio
    async def test_validation_value_error_is_not_converted_to_not_found(self):
        """A genuine validation failure (e.g. invalid role) must still raise ValueError."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        with patch.object(
            repo._cm,
            "add_message",
            side_effect=ValueError("Invalid role 'system'"),
        ):
            with pytest.raises(ValueError) as exc_info:
                await repo.add_message(conv_id, USER_A, "system", "hello")
            assert not isinstance(exc_info.value, ConversationNotFoundError)


# ─────────────────────────────────────────────────────────────────────────────
# list_conversations
# ─────────────────────────────────────────────────────────────────────────────


class TestListConversations:

    @pytest.mark.asyncio
    async def test_returns_empty_list_for_user_with_no_conversations(self):
        repo = InMemoryConversationRepository()
        result = await repo.list_conversations(USER_A)
        assert result == []

    @pytest.mark.asyncio
    async def test_returns_own_conversations(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        result = await repo.list_conversations(USER_A)
        assert len(result) == 1
        assert result[0]["conversation_id"] == conv_id

    @pytest.mark.asyncio
    async def test_does_not_return_other_users_conversations(self):
        repo = InMemoryConversationRepository()
        await repo.create_conversation(USER_B)
        result = await repo.list_conversations(USER_A)
        assert result == []

    @pytest.mark.asyncio
    async def test_response_schema_has_required_fields(self):
        repo = InMemoryConversationRepository()
        await repo.create_conversation(USER_A)
        item = (await repo.list_conversations(USER_A))[0]
        assert "conversation_id" in item
        assert "title" in item
        assert "created_at" in item
        assert "updated_at" in item
        assert "message_count" in item

    @pytest.mark.asyncio
    async def test_title_is_none(self):
        repo = InMemoryConversationRepository()
        await repo.create_conversation(USER_A)
        item = (await repo.list_conversations(USER_A))[0]
        assert item["title"] is None

    @pytest.mark.asyncio
    async def test_zero_message_count_for_new_conversation(self):
        repo = InMemoryConversationRepository()
        await repo.create_conversation(USER_A)
        item = (await repo.list_conversations(USER_A))[0]
        assert item["message_count"] == 0

    @pytest.mark.asyncio
    async def test_message_count_increments_on_add_message(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "hello")
        await repo.add_message(conv_id, USER_A, "assistant", "hi")
        item = (await repo.list_conversations(USER_A))[0]
        assert item["message_count"] == 2

    @pytest.mark.asyncio
    async def test_updated_at_advances_on_add_message_not_get_history(self):
        """updated_at must change after add_message but not after get_history."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        initial_updated = (await repo.list_conversations(USER_A))[0]["updated_at"]

        # get_history must NOT advance updated_at
        await repo.get_history(conv_id, USER_A)
        after_read = (await repo.list_conversations(USER_A))[0]["updated_at"]
        assert after_read == initial_updated

        # add_message MUST advance updated_at
        await repo.add_message(conv_id, USER_A, "user", "msg")
        after_write = (await repo.list_conversations(USER_A))[0]["updated_at"]
        assert after_write > initial_updated

    @pytest.mark.asyncio
    async def test_sorted_by_updated_at_desc(self):
        import time
        repo = InMemoryConversationRepository()
        id_first = await repo.create_conversation(USER_A)
        await repo.add_message(id_first, USER_A, "user", "older")

        time.sleep(0.01)

        id_second = await repo.create_conversation(USER_A)
        await repo.add_message(id_second, USER_A, "user", "newer")

        result = await repo.list_conversations(USER_A)
        ids = [r["conversation_id"] for r in result]
        assert ids.index(id_second) < ids.index(id_first)

    @pytest.mark.asyncio
    async def test_cleaned_up_conversation_absent_from_list(self):
        """After cleanup evicts an expired conversation it must not appear in the list."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        # Force expiry
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        repo._cm._conversations[conv_id]["last_accessed"] = old_time
        await repo.cleanup_old_conversations()

        result = await repo.list_conversations(USER_A)
        assert all(r["conversation_id"] != conv_id for r in result)


# ─────────────────────────────────────────────────────────────────────────────
# delete_conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestDeleteConversation:

    @pytest.mark.asyncio
    async def test_returns_true_for_owned_conversation(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)

        result = await repo.delete_conversation(conv_id, USER_A)

        assert result is True

    @pytest.mark.asyncio
    async def test_returns_false_for_nonexistent_conversation(self):
        repo = InMemoryConversationRepository()

        result = await repo.delete_conversation("conv_nonexistent1", USER_A)

        assert result is False

    @pytest.mark.asyncio
    async def test_returns_false_for_cross_user(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)

        result = await repo.delete_conversation(conv_id, USER_B)

        assert result is False

    @pytest.mark.asyncio
    async def test_nonexistent_and_cross_user_indistinguishable(self):
        """Non-enumerating: both return False."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)

        cross_user = await repo.delete_conversation(conv_id, USER_B)
        missing = await repo.delete_conversation("conv_doesnotexist", USER_A)

        assert cross_user is False
        assert missing is False

    @pytest.mark.asyncio
    async def test_second_delete_returns_false(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)

        first = await repo.delete_conversation(conv_id, USER_A)
        second = await repo.delete_conversation(conv_id, USER_A)

        assert first is True
        assert second is False

    @pytest.mark.asyncio
    async def test_deleted_conversation_absent_from_get_history(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "hello")

        await repo.delete_conversation(conv_id, USER_A)

        assert await repo.get_history(conv_id, USER_A) is None

    @pytest.mark.asyncio
    async def test_deleted_conversation_absent_from_list_conversations(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)

        await repo.delete_conversation(conv_id, USER_A)

        result = await repo.list_conversations(USER_A)
        assert all(r["conversation_id"] != conv_id for r in result)

    @pytest.mark.asyncio
    async def test_owner_map_entry_removed_after_delete(self):
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)

        await repo.delete_conversation(conv_id, USER_A)

        assert conv_id not in repo._owner_map

    @pytest.mark.asyncio
    async def test_cross_user_delete_does_not_remove_conversation(self):
        """Failed delete (wrong user) must leave the conversation intact."""
        repo = InMemoryConversationRepository()
        conv_id = await repo.create_conversation(USER_A)
        await repo.add_message(conv_id, USER_A, "user", "still here")

        await repo.delete_conversation(conv_id, USER_B)

        assert await repo.get_history(conv_id, USER_A) is not None
