"""
In-memory conversation store for multi-turn query sessions.

Conversations are keyed by a generated ID (format: conv_<12 hex chars>).
Each entry holds an ordered message list and a last-accessed timestamp
used for TTL-based cleanup.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional


class ConversationManager:
    """In-memory conversation store with sliding-window history and TTL expiry."""

    MAX_HISTORY_MESSAGES: int = 10
    MAX_MESSAGE_LENGTH: int = 32_000
    TTL_HOURS: int = 1
    _VALID_ROLES: frozenset = frozenset({"user", "assistant"})

    def __init__(self) -> None:
        self._conversations: Dict[str, Dict[str, Any]] = {}

    # ── Public API ────────────────────────────────────────────────────

    def create_conversation(self) -> str:
        """Create a new conversation and return its ID (conv_<12 hex chars>)."""
        conv_id = f"conv_{uuid.uuid4().hex[:12]}"
        self._conversations[conv_id] = {
            "messages": [],
            "last_accessed": datetime.now(timezone.utc),
        }
        return conv_id

    def add_message(
        self,
        conv_id: str,
        role: str,
        content: str,
        sources: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Append a message to the conversation and slide the history window.

        Raises ValueError if conv_id does not exist, role is invalid,
        content is empty, or content exceeds MAX_MESSAGE_LENGTH.
        """
        if conv_id not in self._conversations:
            raise ValueError(f"Conversation {conv_id!r} not found")
        if role not in self._VALID_ROLES:
            raise ValueError(f"Invalid role {role!r}. Must be 'user' or 'assistant'")
        if not content.strip():
            raise ValueError("Message content cannot be empty")
        if len(content) > self.MAX_MESSAGE_LENGTH:
            raise ValueError(
                f"Message content exceeds maximum length of {self.MAX_MESSAGE_LENGTH} characters"
            )

        message: Dict[str, Any] = {"role": role, "content": content}
        if sources:
            message["sources"] = sources

        store = self._conversations[conv_id]
        store["messages"].append(message)
        store["last_accessed"] = datetime.now(timezone.utc)

        # Keep only the most recent N messages (sliding window)
        if len(store["messages"]) > self.MAX_HISTORY_MESSAGES:
            store["messages"] = store["messages"][-self.MAX_HISTORY_MESSAGES :]

    def get_history(self, conv_id: str) -> List[Dict[str, Any]]:
        """Return a snapshot of the message list for a conversation.

        Returns a shallow copy so callers cannot mutate the internal store.
        Updates last_accessed. Raises ValueError if conv_id does not exist.
        """
        if conv_id not in self._conversations:
            raise ValueError(f"Conversation {conv_id!r} not found")

        self._conversations[conv_id]["last_accessed"] = datetime.now(timezone.utc)
        return list(self._conversations[conv_id]["messages"])

    def conversation_exists(self, conv_id: str) -> bool:
        """Return True if conv_id is currently held in memory.

        Does not update last_accessed. Safe to call from cleanup logic
        without affecting TTL expiry behaviour.
        """
        return conv_id in self._conversations

    def cleanup_old_conversations(self) -> int:
        """Remove conversations not accessed within TTL_HOURS.

        Returns the number of conversations removed.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.TTL_HOURS)
        before = len(self._conversations)
        self._conversations = {
            k: v
            for k, v in self._conversations.items()
            if v["last_accessed"] > cutoff
        }
        return before - len(self._conversations)
