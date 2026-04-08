"""PostgreSQL-backed conversation repository.

Stores conversations and messages in the user_data database.
Ownership is enforced on every write and read — cross-user access is
indistinguishable from a missing conversation (non-enumerating semantics).

JSONB notes:
- asyncpg does NOT auto-serialize Python objects to JSONB on write.
  Always pass json.dumps(value) + a $N::jsonb cast.
- asyncpg DOES auto-deserialize JSONB to Python on read (no json.loads needed).

conversations.updated_at:
- The schema has no auto-update trigger on this column.
- add_message explicitly updates it so retention cleanup tracks last activity,
  not creation time.
"""

import json
import os

from repositories.base import AbstractConversationRepository, ConversationNotFoundError

_MAX_CONTENT_LENGTH = 32_000  # matches ConversationManager.MAX_MESSAGE_LENGTH


class PostgresConversationRepository(AbstractConversationRepository):

    def __init__(self, pool) -> None:
        self._pool = pool
        self._retention_days = int(os.getenv("CONV_RETENTION_DAYS", "30"))

    async def create_conversation(self, user_id: str) -> str:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO conversations (user_id) VALUES ($1::uuid) RETURNING id",
                user_id,
            )
        return str(row["id"])

    async def get_history(self, conversation_id: str, user_id: str) -> list[dict] | None:
        """Return messages for the conversation, or None if not found / not owned.

        Two queries are intentional: a single JOIN cannot cleanly distinguish
        "not found/unauthorized" (return None) from "owned but no messages yet"
        (return []). The extra round trip is negligible at this scale.
        """
        async with self._pool.acquire() as conn:
            owner = await conn.fetchval(
                "SELECT id FROM conversations "
                "WHERE id = $1::uuid AND user_id = $2::uuid",
                conversation_id, user_id,
            )
            if owner is None:
                return None  # Non-enumerating: missing and cross-user are identical

            rows = await conn.fetch(
                "SELECT role, content, sources FROM messages "
                "WHERE conversation_id = $1::uuid ORDER BY created_at ASC",
                conversation_id,
            )
        return [_row_to_message(r) for r in rows]

    async def add_message(
        self,
        conversation_id: str,
        user_id: str,
        role: str,
        content: str,
        sources: list | None = None,
    ) -> None:
        if role not in ("user", "assistant"):
            raise ValueError(f"Invalid role {role!r}")
        if not content.strip():
            raise ValueError("Message content cannot be empty")
        if len(content) > _MAX_CONTENT_LENGTH:
            raise ValueError(
                f"Message content exceeds maximum length of {_MAX_CONTENT_LENGTH} characters"
            )

        # asyncpg does NOT auto-serialize Python objects to JSONB on write.
        # Must pass json.dumps(sources) + $4::jsonb cast.
        sources_json = json.dumps(sources) if sources is not None else None

        async with self._pool.acquire() as conn:
            async with conn.transaction():
                # Single-query ownership check + insert via WHERE EXISTS.
                # If RETURNING produces no row, the conversation is missing or not owned.
                row = await conn.fetchrow(
                    """INSERT INTO messages (conversation_id, role, content, sources)
                       SELECT $1::uuid, $2, $3, $4::jsonb
                       WHERE EXISTS (
                           SELECT 1 FROM conversations
                           WHERE id = $1::uuid AND user_id = $5::uuid
                       )
                       RETURNING id""",
                    conversation_id, role, content, sources_json, user_id,
                )
                if row is None:
                    raise ConversationNotFoundError(conversation_id)

                # Update activity timestamp inside the same transaction so INSERT
                # and UPDATE are atomic. conversations.updated_at has no auto-update
                # trigger; this keeps the retention cleanup correct.
                await conn.execute(
                    "UPDATE conversations SET updated_at = NOW() WHERE id = $1::uuid",
                    conversation_id,
                )

    async def list_conversations(self, user_id: str) -> list[dict]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    c.id            AS conversation_id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    COUNT(m.id)     AS message_count
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                WHERE c.user_id = $1::uuid
                GROUP BY c.id, c.title, c.created_at, c.updated_at
                ORDER BY c.updated_at DESC
                """,
                user_id,
            )
        return [
            {
                "conversation_id": str(row["conversation_id"]),
                "title": row["title"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "message_count": int(row["message_count"]),
            }
            for row in rows
        ]

    async def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        """Delete a conversation owned by user_id.

        Returns True if deleted, False if not found or not owned (non-enumerating).
        Cascades to messages and bookmarks via FK ON DELETE CASCADE.
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "DELETE FROM conversations WHERE id = $1::uuid AND user_id = $2::uuid RETURNING id",
                conversation_id,
                user_id,
            )
        return row is not None

    async def cleanup_old_conversations(self) -> int:
        """Delete conversations inactive for CONV_RETENTION_DAYS (default 30).

        Relies on updated_at being maintained by add_message. Cascades to messages.
        """
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "DELETE FROM conversations "
                "WHERE updated_at < NOW() - ($1 * INTERVAL '1 day') "
                "RETURNING id",
                self._retention_days,
            )
        return len(rows)


def _row_to_message(row) -> dict:
    msg = {"role": row["role"], "content": row["content"]}
    if row["sources"] is not None:
        # asyncpg auto-deserializes JSONB to Python on read — no json.loads() needed
        msg["sources"] = row["sources"]
    return msg
