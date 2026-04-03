"""
In-memory conversation repository.

Transitional, single-process adapter that delegates storage to ConversationManager
and adds ownership tracking via an internal owner map.

All conversation state is lost on process restart. This is intentional —
this adapter preserves current behaviour while PR C adds a PostgreSQL-backed
repository. PR C will introduce conditional selection: when USER_DB_URL is set
the app uses the Postgres adapter; when absent it falls back to this adapter.
"""

from conversation_manager import ConversationManager
from repositories.base import AbstractConversationRepository, ConversationNotFoundError


class InMemoryConversationRepository(AbstractConversationRepository):
    """Wraps ConversationManager with per-user ownership enforcement.

    The ConversationManager handles TTL expiry, sliding-window history, and
    message validation. This class adds an ``_owner_map`` dict that maps each
    conversation ID to the user_id that created it, and enforces that only the
    owning user can read or write a conversation.

    Because this is a transitional adapter all state is process-local and lost
    on restart. PR C replaces this with a PostgreSQL-backed repository.
    """

    def __init__(self) -> None:
        self._cm = ConversationManager()
        # conv_id → user_id of the creating user
        self._owner_map: dict[str, str] = {}

    async def create_conversation(self, user_id: str) -> str:
        """Create a new conversation owned by user_id and return its ID."""
        conv_id = self._cm.create_conversation()
        self._owner_map[conv_id] = user_id
        return conv_id

    async def get_history(
        self, conversation_id: str, user_id: str
    ) -> list[dict] | None:
        """Return the message list, or None if not found or not owned by user_id.

        Both missing and cross-user cases return None so callers cannot
        distinguish them (non-enumerating semantics).
        """
        if user_id is None or self._owner_map.get(conversation_id) != user_id:
            return None
        try:
            return self._cm.get_history(conversation_id)
        except ValueError:
            # ConversationManager evicted the conversation between the owner_map
            # check and the get_history call (e.g. cleanup ran concurrently in
            # the asyncio event loop between awaits). Treat as not found.
            return None

    async def add_message(
        self,
        conversation_id: str,
        user_id: str,
        role: str,
        content: str,
        sources: list | None = None,
    ) -> None:
        """Append a message to a conversation owned by user_id.

        Raises:
            ConversationNotFoundError: if conversation_id does not exist or
                is not owned by user_id (non-enumerating).
            ValueError: if role or content fail ConversationManager validation.
        """
        if user_id is None or self._owner_map.get(conversation_id) != user_id:
            raise ConversationNotFoundError(conversation_id)
        # Ownership confirmed. The only expected CM errors are validation failures
        # (invalid role, empty/over-length content). However, cleanup can evict the
        # conversation between the owner_map check and the CM call (TOCTOU), causing
        # CM to raise ValueError("... not found"). Detect that case and convert it to
        # ConversationNotFoundError so callers receive a consistent 404 rather than a 500.
        try:
            self._cm.add_message(conversation_id, role, content, sources)
        except ValueError as exc:
            if "not found" in str(exc).lower():
                raise ConversationNotFoundError(conversation_id) from exc
            raise  # validation error — propagate unchanged

    async def cleanup_old_conversations(self) -> int:
        """Evict TTL-expired conversations and purge their owner_map entries.

        Returns the number of conversations removed.
        """
        removed = self._cm.cleanup_old_conversations()
        # Purge owner_map entries for conversations CM has evicted.
        # conversation_exists() has no side effects (no last_accessed update).
        stale = [k for k in self._owner_map if not self._cm.conversation_exists(k)]
        for k in stale:
            del self._owner_map[k]
        return removed
