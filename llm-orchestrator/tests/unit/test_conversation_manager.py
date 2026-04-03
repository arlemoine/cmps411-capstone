"""Unit tests for ConversationManager."""

import re
import time
from datetime import datetime, timedelta, timezone

import pytest

from conversation_manager import ConversationManager


# ─────────────────────────────────────────────────────────────────────────────
# create_conversation()
# ─────────────────────────────────────────────────────────────────────────────


class TestCreateConversation:

    def test_returns_string(self):
        cm = ConversationManager()
        assert isinstance(cm.create_conversation(), str)

    def test_id_matches_expected_format(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        assert re.match(
            r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
            conv_id,
            re.IGNORECASE,
        ), f"ID does not match expected format: {conv_id!r}"

    def test_each_id_is_unique(self):
        cm = ConversationManager()
        ids = {cm.create_conversation() for _ in range(100)}
        assert len(ids) == 100

    def test_conversation_is_stored(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        assert cm.get_history(conv_id) == []


# ─────────────────────────────────────────────────────────────────────────────
# add_message()
# ─────────────────────────────────────────────────────────────────────────────


class TestAddMessage:

    def test_message_appears_in_history(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        cm.add_message(conv_id, "user", "Hello, world")

        history = cm.get_history(conv_id)
        assert len(history) == 1
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "Hello, world"

    def test_message_order_is_preserved(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        cm.add_message(conv_id, "user", "First")
        cm.add_message(conv_id, "assistant", "Second")
        cm.add_message(conv_id, "user", "Third")

        history = cm.get_history(conv_id)
        assert history[0]["content"] == "First"
        assert history[1]["content"] == "Second"
        assert history[2]["content"] == "Third"

    def test_raises_for_nonexistent_conversation(self):
        cm = ConversationManager()
        with pytest.raises(ValueError, match="not found"):
            cm.add_message("conv_doesnotexist", "user", "Hello")

    def test_raises_for_invalid_role(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        with pytest.raises(ValueError, match="Invalid role"):
            cm.add_message(conv_id, "system", "You are a helpful assistant")

    def test_raises_for_empty_content(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        with pytest.raises(ValueError):
            cm.add_message(conv_id, "user", "   ")

    def test_sources_stored_when_provided(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        sources = [{"citation": "[1]", "type": "rag", "description": "Clinical guidelines"}]

        cm.add_message(conv_id, "assistant", "Here is the answer.", sources=sources)

        history = cm.get_history(conv_id)
        assert "sources" in history[0]
        assert history[0]["sources"] == sources

    def test_no_sources_key_when_none(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        cm.add_message(conv_id, "user", "A question", sources=None)

        assert "sources" not in cm.get_history(conv_id)[0]

    def test_empty_sources_list_not_stored(self):
        """sources=[] is falsy, so the 'if sources:' guard treats it the same as None."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        cm.add_message(conv_id, "user", "A question", sources=[])

        assert "sources" not in cm.get_history(conv_id)[0]

    def test_message_at_max_length_is_accepted(self):
        """A message at exactly MAX_MESSAGE_LENGTH characters must be stored."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        content = "x" * ConversationManager.MAX_MESSAGE_LENGTH

        cm.add_message(conv_id, "user", content)

        assert len(cm.get_history(conv_id)[0]["content"]) == ConversationManager.MAX_MESSAGE_LENGTH

    def test_message_exceeding_max_length_raises(self):
        """A message one character over MAX_MESSAGE_LENGTH must raise ValueError."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        too_long = "x" * (ConversationManager.MAX_MESSAGE_LENGTH + 1)

        with pytest.raises(ValueError):
            cm.add_message(conv_id, "user", too_long)

    def test_unicode_content_is_stored_correctly(self):
        """Multi-byte characters and emoji must round-trip through storage unchanged."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        content = "Hello 世界 🌍 café"

        cm.add_message(conv_id, "user", content)

        assert cm.get_history(conv_id)[0]["content"] == content

    def test_sliding_window_enforced(self):
        """Adding more than MAX_HISTORY_MESSAGES keeps only the most recent N."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        for i in range(12):
            cm.add_message(conv_id, "user", f"Message {i}")

        history = cm.get_history(conv_id)
        assert len(history) == 10
        assert history[0]["content"] == "Message 2"
        assert history[-1]["content"] == "Message 11"

    def test_sliding_window_exactly_at_limit(self):
        """Adding exactly MAX_HISTORY_MESSAGES messages does not trigger eviction."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        for i in range(ConversationManager.MAX_HISTORY_MESSAGES):
            cm.add_message(conv_id, "user", f"Message {i}")

        assert len(cm.get_history(conv_id)) == ConversationManager.MAX_HISTORY_MESSAGES


# ─────────────────────────────────────────────────────────────────────────────
# get_history()
# ─────────────────────────────────────────────────────────────────────────────


class TestGetHistory:

    def test_raises_for_nonexistent_conversation(self):
        cm = ConversationManager()
        with pytest.raises(ValueError, match="not found"):
            cm.get_history("conv_doesnotexist")

    def test_returns_empty_list_for_new_conversation(self):
        cm = ConversationManager()
        assert cm.get_history(cm.create_conversation()) == []

    def test_returns_copy_not_reference(self):
        """Mutating the returned list must not affect the internal store."""
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        cm.add_message(conv_id, "user", "Original")

        returned = cm.get_history(conv_id)
        returned.append({"role": "user", "content": "INJECTED"})

        assert len(cm.get_history(conv_id)) == 1

    def test_updates_last_accessed_on_read(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        before = cm._conversations[conv_id]["last_accessed"]

        time.sleep(0.01)
        cm.get_history(conv_id)

        assert cm._conversations[conv_id]["last_accessed"] > before


# ─────────────────────────────────────────────────────────────────────────────
# cleanup_old_conversations()
# ─────────────────────────────────────────────────────────────────────────────


class TestCleanupOldConversations:

    def test_returns_zero_when_nothing_to_clean(self):
        cm = ConversationManager()
        cm.create_conversation()
        assert cm.cleanup_old_conversations() == 0

    def test_removes_expired_conversations(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()

        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        cm._conversations[conv_id]["last_accessed"] = old_time

        assert cm.cleanup_old_conversations() == 1
        with pytest.raises(ValueError):
            cm.get_history(conv_id)

    def test_preserves_recent_conversations(self):
        cm = ConversationManager()
        fresh_id = cm.create_conversation()
        stale_id = cm.create_conversation()

        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        cm._conversations[stale_id]["last_accessed"] = old_time

        assert cm.cleanup_old_conversations() == 1
        assert cm.get_history(fresh_id) == []

    def test_returns_correct_count(self):
        cm = ConversationManager()
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)

        for _ in range(3):
            conv_id = cm.create_conversation()
            cm._conversations[conv_id]["last_accessed"] = old_time

        assert cm.cleanup_old_conversations() == 3


# ─────────────────────────────────────────────────────────────────────────────
# conversation_exists
# ─────────────────────────────────────────────────────────────────────────────


class TestConversationExists:

    def test_returns_true_for_existing_conversation(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        assert cm.conversation_exists(conv_id) is True

    def test_returns_false_for_nonexistent_id(self):
        cm = ConversationManager()
        assert cm.conversation_exists("conv_doesnotexist") is False

    def test_returns_false_after_cleanup_removes_conversation(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        old_time = datetime.now(timezone.utc) - timedelta(hours=2)
        cm._conversations[conv_id]["last_accessed"] = old_time
        cm.cleanup_old_conversations()
        assert cm.conversation_exists(conv_id) is False

    def test_does_not_update_last_accessed(self):
        cm = ConversationManager()
        conv_id = cm.create_conversation()
        before = cm._conversations[conv_id]["last_accessed"]
        cm.conversation_exists(conv_id)
        after = cm._conversations[conv_id]["last_accessed"]
        assert before == after
