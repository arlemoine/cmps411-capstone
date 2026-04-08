"""
In-memory conversation repository.

Single-process adapter that delegates storage to ConversationManager
and adds ownership tracking via an internal owner map.

All conversation state is lost on process restart. This adapter is
retained for test fixture injection only — it is not used at runtime.
The production runtime uses PostgresConversationRepository exclusively.
"""

from datetime import datetime, timezone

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
        # conv_id → {created_at, updated_at, title}
        self._meta_map: dict[str, dict] = {}

    async def create_conversation(self, user_id: str) -> str:
        """Create a new conversation owned by user_id and return its ID."""
        conv_id = self._cm.create_conversation()
        self._owner_map[conv_id] = user_id
        now = datetime.now(timezone.utc)
        self._meta_map[conv_id] = {"created_at": now, "updated_at": now, "title": None, "message_count": 0}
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
        # Advance updated_at and message_count to match Postgres semantics (write-only, not read)
        if conversation_id in self._meta_map:
            self._meta_map[conversation_id]["updated_at"] = datetime.now(timezone.utc)
            self._meta_map[conversation_id]["message_count"] += 1

    async def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        """Delete a conversation owned by user_id.

        Returns True if deleted, False if not found or not owned (non-enumerating).
        """
        if user_id is None or self._owner_map.get(conversation_id) != user_id:
            return False
        # Remove from ConversationManager backing store to prevent orphaned entries
        # (_cm._conversations is accessed directly here as CM has no delete method;
        # this is consistent with how tests access _cm._conversations directly)
        self._cm._conversations.pop(conversation_id, None)
        del self._owner_map[conversation_id]
        self._meta_map.pop(conversation_id, None)
        return True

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
            self._meta_map.pop(k, None)
        return removed

    async def list_conversations(self, user_id: str) -> list[dict]:
        results = []
        for conv_id, owner in self._owner_map.items():
            if owner != user_id:
                continue
            meta = self._meta_map.get(conv_id, {})
            if "created_at" not in meta or "updated_at" not in meta:
                continue  # skip orphaned owner_map entry
            results.append({
                "conversation_id": conv_id,
                "title": meta.get("title"),
                "created_at": meta["created_at"],
                "updated_at": meta["updated_at"],
                "message_count": meta.get("message_count", 0),
            })
        results.sort(key=lambda x: x["updated_at"], reverse=True)
        return results
