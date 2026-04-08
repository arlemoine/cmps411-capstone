"""
Abstract conversation repository interface.

All concrete implementations (in-memory, PostgreSQL) must satisfy this contract.
ConversationNotFoundError is defined here so both repository and service layers
can import it from a single location without circular dependencies.
"""

from abc import ABC, abstractmethod


class ConversationNotFoundError(Exception):
    """Raised when a conversation does not exist or the caller is not its owner.

    These two cases are intentionally indistinguishable to prevent enumeration
    of conversation IDs belonging to other users (non-enumerating 404 semantics).
    """


class AbstractConversationRepository(ABC):
    """Interface for conversation persistence.

    All methods accept a user_id that is used to enforce ownership.
    Implementations must never return data for a conversation the given
    user_id does not own.
    """

    @abstractmethod
    async def create_conversation(self, user_id: str) -> str:
        """Create a new conversation owned by user_id and return its ID."""

    @abstractmethod
    async def get_history(
        self, conversation_id: str, user_id: str
    ) -> list[dict] | None:
        """Return the message list for a conversation, or None if not found or not owned.

        Returning None (rather than raising) for both missing and unauthorized cases
        keeps the caller unable to distinguish them — callers should convert None
        to a non-enumerating 404 response.
        """

    @abstractmethod
    async def add_message(
        self,
        conversation_id: str,
        user_id: str,
        role: str,
        content: str,
        sources: list | None = None,
    ) -> None:
        """Append a message to a conversation.

        Raises:
            ConversationNotFoundError: if conversation_id does not exist or
                is not owned by user_id (non-enumerating).
            ValueError: if role or content fail validation.
        """

    @abstractmethod
    async def list_conversations(self, user_id: str) -> list[dict]:
        """Return summary list of all conversations owned by user_id.

        Each dict has keys: conversation_id (str), title (str|None),
        created_at (datetime), updated_at (datetime), message_count (int).

        Sorted by updated_at DESC (most recently active first).
        updated_at reflects the last message write — not reads, not creation
        (at creation, updated_at == created_at).

        Returns [] if the user has no conversations.
        Unexpected I/O errors propagate normally.
        """

    @abstractmethod
    async def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        """Delete a conversation owned by user_id.

        Returns True if the conversation existed and was deleted.
        Returns False if the conversation does not exist or is not owned by user_id.
        Both cases return False (non-enumerating — callers cannot distinguish them).
        Unexpected I/O errors propagate normally.
        """

    async def cleanup_old_conversations(self) -> int:
        """Evict expired conversations and return the count removed.

        Default implementation is a no-op — only in-memory adapters need this.
        Persistent backends handle expiry at the database layer.
        """
        return 0
