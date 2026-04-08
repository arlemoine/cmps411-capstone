"""
Unit tests for ConversationService.

Uses a mock AbstractConversationRepository so these tests are fully isolated
from storage implementation details.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from repositories.base import ConversationNotFoundError
from services.conversation_service import ConversationService

USER_ID = "user-sub-test"
CONV_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"


def _make_service(repo: MagicMock) -> ConversationService:
    return ConversationService(repo=repo, user_id=USER_ID)


def _make_repo() -> MagicMock:
    repo = MagicMock()
    repo.create_conversation = AsyncMock()
    repo.get_history = AsyncMock()
    repo.add_message = AsyncMock()
    repo.list_conversations = AsyncMock()
    repo.delete_conversation = AsyncMock()
    return repo


# ─────────────────────────────────────────────────────────────────────────────
# create_conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestCreateConversation:

    @pytest.mark.asyncio
    async def test_delegates_to_repo_and_returns_id(self):
        repo = _make_repo()
        repo.create_conversation.return_value = CONV_ID
        service = _make_service(repo)

        result = await service.create_conversation()

        repo.create_conversation.assert_awaited_once_with(USER_ID)
        assert result == CONV_ID


# ─────────────────────────────────────────────────────────────────────────────
# get_history
# ─────────────────────────────────────────────────────────────────────────────


class TestGetHistory:

    @pytest.mark.asyncio
    async def test_returns_messages_when_repo_returns_list(self):
        repo = _make_repo()
        messages = [{"role": "user", "content": "hello"}]
        repo.get_history.return_value = messages
        service = _make_service(repo)

        result = await service.get_history(CONV_ID)

        repo.get_history.assert_awaited_once_with(CONV_ID, USER_ID)
        assert result == messages

    @pytest.mark.asyncio
    async def test_raises_conversation_not_found_when_repo_returns_none(self):
        repo = _make_repo()
        repo.get_history.return_value = None
        service = _make_service(repo)

        with pytest.raises(ConversationNotFoundError):
            await service.get_history(CONV_ID)

    @pytest.mark.asyncio
    async def test_raises_for_empty_string_none_sentinel(self):
        """Ensure None (not empty list) triggers the exception."""
        repo = _make_repo()
        repo.get_history.return_value = []  # empty list is valid, not an error
        service = _make_service(repo)

        result = await service.get_history(CONV_ID)
        assert result == []


# ─────────────────────────────────────────────────────────────────────────────
# add_message
# ─────────────────────────────────────────────────────────────────────────────


class TestAddMessage:

    @pytest.mark.asyncio
    async def test_delegates_to_repo(self):
        repo = _make_repo()
        service = _make_service(repo)

        await service.add_message(CONV_ID, "user", "hello", sources=None)

        repo.add_message.assert_awaited_once_with(
            CONV_ID, USER_ID, "user", "hello", None
        )

    @pytest.mark.asyncio
    async def test_delegates_sources_to_repo(self):
        repo = _make_repo()
        service = _make_service(repo)
        sources = [{"citation": "[1]", "type": "rag", "title": "Doc"}]

        await service.add_message(CONV_ID, "assistant", "answer", sources=sources)

        repo.add_message.assert_awaited_once_with(
            CONV_ID, USER_ID, "assistant", "answer", sources
        )

    @pytest.mark.asyncio
    async def test_propagates_conversation_not_found_from_repo(self):
        repo = _make_repo()
        repo.add_message.side_effect = ConversationNotFoundError(CONV_ID)
        service = _make_service(repo)

        with pytest.raises(ConversationNotFoundError):
            await service.add_message(CONV_ID, "user", "hi")

    @pytest.mark.asyncio
    async def test_propagates_value_error_validation_from_repo(self):
        repo = _make_repo()
        repo.add_message.side_effect = ValueError("Message content cannot be empty")
        service = _make_service(repo)

        with pytest.raises(ValueError):
            await service.add_message(CONV_ID, "user", "")


# ─────────────────────────────────────────────────────────────────────────────
# list_conversations
# ─────────────────────────────────────────────────────────────────────────────


class TestListConversations:

    @pytest.mark.asyncio
    async def test_delegates_to_repo_with_bound_user_id(self):
        """Service passes its bound user_id to repo — caller never provides identity."""
        repo = _make_repo()
        repo.list_conversations.return_value = []
        service = _make_service(repo)

        await service.list_conversations()

        repo.list_conversations.assert_awaited_once_with(USER_ID)

    @pytest.mark.asyncio
    async def test_returns_repo_result_unmodified(self):
        from datetime import datetime, timezone
        repo = _make_repo()
        now = datetime.now(timezone.utc)
        summary = {
            "conversation_id": CONV_ID,
            "title": None,
            "created_at": now,
            "updated_at": now,
            "message_count": 3,
        }
        repo.list_conversations.return_value = [summary]
        service = _make_service(repo)

        result = await service.list_conversations()

        assert result == [summary]

    @pytest.mark.asyncio
    async def test_returns_empty_list_when_repo_returns_empty(self):
        repo = _make_repo()
        repo.list_conversations.return_value = []
        service = _make_service(repo)

        result = await service.list_conversations()

        assert result == []


# ─────────────────────────────────────────────────────────────────────────────
# delete_conversation
# ─────────────────────────────────────────────────────────────────────────────


class TestDeleteConversation:

    @pytest.mark.asyncio
    async def test_delegates_to_repo_with_bound_user_id(self):
        """Service passes its bound user_id to repo — caller never provides identity."""
        repo = _make_repo()
        repo.delete_conversation.return_value = True
        service = _make_service(repo)

        await service.delete_conversation(CONV_ID)

        repo.delete_conversation.assert_awaited_once_with(CONV_ID, USER_ID)

    @pytest.mark.asyncio
    async def test_raises_conversation_not_found_when_repo_returns_false(self):
        repo = _make_repo()
        repo.delete_conversation.return_value = False
        service = _make_service(repo)

        with pytest.raises(ConversationNotFoundError):
            await service.delete_conversation(CONV_ID)

    @pytest.mark.asyncio
    async def test_returns_none_on_success(self):
        repo = _make_repo()
        repo.delete_conversation.return_value = True
        service = _make_service(repo)

        result = await service.delete_conversation(CONV_ID)

        assert result is None
