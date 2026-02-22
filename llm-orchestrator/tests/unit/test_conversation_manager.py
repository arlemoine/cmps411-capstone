"""
Unit tests for ConversationManager.

These are pure unit tests — no HTTP, no mocks, no external dependencies.
ConversationManager is a plain Python class, so every test here runs in
milliseconds and works without Docker or AWS credentials.

Test classes map directly to public methods:
  TestCreateConversation  →  create_conversation()
  TestAddMessage          →  add_message()
  TestGetHistory          →  get_history()
  TestCleanupOldConversations  →  cleanup_old_conversations()
"""

from conversation_manager import ConversationManager


class TestCreateConversation:
    pass


class TestAddMessage:
    pass


class TestGetHistory:
    pass


class TestCleanupOldConversations:
    pass
