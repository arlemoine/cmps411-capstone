"""
Conversation service — user-scoped access layer.

ConversationService is constructed once per request with a specific user_id
bound at creation time. It wraps the repository and converts repository-level
None returns into typed ConversationNotFoundError exceptions so route handlers
deal only with exceptions, not None-checks.
"""

from models import ConversationNotFoundError

__all__ = ["ConversationService"]


class ConversationService:
    """Conversation access scoped to a single authenticated user.

    Instantiate once per request via the ``get_conversation_service`` FastAPI
    dependency, which binds ``user_id`` from the verified JWT principal.

    All operations are implicitly scoped to the bound user — callers never
    pass user_id directly, which prevents accidental cross-user access in
    route handler code.
    """

    def __init__(self, repo, user_id: str) -> None:
        self._repo = repo
        self._user_id = user_id

    async def create_conversation(self) -> str:
        """Create a new conversation owned by the current user and return its ID."""
        return await self._repo.create_conversation(self._user_id)

    async def get_history(self, conversation_id: str) -> list[dict]:
        """Return the message list for a conversation.

        Raises:
            ConversationNotFoundError: if the conversation does not exist or
                is not owned by the current user (non-enumerating).
        """
        history = await self._repo.get_history(conversation_id, self._user_id)
        if history is None:
            raise ConversationNotFoundError(conversation_id)
        return history

    async def list_conversations(self) -> list[dict]:
        """Return summary of all conversations owned by the current user.

        Sorted by updated_at DESC. Returns [] if none exist.
        Unexpected I/O errors propagate normally.
        """
        return await self._repo.list_conversations(self._user_id)

    async def update_conversation_title(self, conversation_id: str, title: str) -> None:
        """Update the title of a conversation owned by the current user.

        Raises:
            ConversationNotFoundError: if the conversation does not exist or
                is not owned by the current user (non-enumerating).
            ValueError: if title fails validation.
        """
        updated = await self._repo.update_conversation_title(conversation_id, self._user_id, title)
        if not updated:
            raise ConversationNotFoundError(conversation_id)

    async def delete_conversation(self, conversation_id: str) -> None:
        """Delete a conversation owned by the current user.

        Raises:
            ConversationNotFoundError: if the conversation does not exist or
                is not owned by the current user (non-enumerating).
        """
        deleted = await self._repo.delete_conversation(conversation_id, self._user_id)
        if not deleted:
            raise ConversationNotFoundError(conversation_id)

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        sources: list | None = None,
    ) -> None:
        """Append a message to a conversation owned by the current user.

        Raises:
            ConversationNotFoundError: if the conversation does not exist or
                is not owned by the current user (non-enumerating).
            ValueError: if role or content fail validation.
        """
        await self._repo.add_message(
            conversation_id, self._user_id, role, content, sources
        )
