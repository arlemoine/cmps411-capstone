"""Title generation service -- single non-streaming Bedrock call after first exchange.

TitleService always returns a title: it tries LLM generation first, then falls
back to a cleaned version of the first user message. Returns None only if both
produce empty strings (practically impossible given a non-empty query).
"""

import logging
import re

from services.bedrock_service import BedrockService, BedrockServiceError

logger = logging.getLogger("orchestrator.title")

_TITLE_SYSTEM_PROMPT = (
    "You are a conversation title generator. Given the first user message and the "
    "assistant's first response, produce a concise title of at most 60 characters "
    "that describes the topic.\n\n"
    "Rules:\n"
    "- Output ONLY the title text -- no preamble, no explanation, no quotes.\n"
    "- Do not end with punctuation unless it is part of an acronym or abbreviation.\n"
    "- The title MUST be 60 characters or fewer. Count carefully.\n"
    "Examples: 'Patient 1 Medications', 'Diabetes Protocol Review', 'Lab Results Summary'"
)

_FALLBACK_MAX_CHARS = 60
_DB_MAX_CHARS = 255  # Safety net matching conversations.title VARCHAR(255)

# Strips surrounding ASCII quotes, backticks, and Unicode smart quotes/apostrophes.
# ‘ = left single quotation mark
# ’ = right single quotation mark / apostrophe
# “ = left double quotation mark
# ” = right double quotation mark
_STRIP_QUOTES_RE = re.compile(
    r'^["\'`‘’“”]+'
    r'|'
    r'["\'`‘’“”]+$'
)
_STRIP_TRAILING_PUNCT_RE = re.compile(r'[.!?,;:]+$')


def _sanitize(text: str) -> str:
    """Strip surrounding quotes, trailing punctuation, and excess whitespace."""
    text = _STRIP_QUOTES_RE.sub("", text).strip()
    text = _STRIP_TRAILING_PUNCT_RE.sub("", text).strip()
    return text[:_DB_MAX_CHARS].strip()


def _fallback_title(user_message: str) -> str | None:
    """Truncate the first user message to _FALLBACK_MAX_CHARS chars."""
    cleaned = user_message.strip()
    if not cleaned:
        return None
    if len(cleaned) > _FALLBACK_MAX_CHARS:
        return cleaned[: _FALLBACK_MAX_CHARS - 3].rstrip() + "..."
    return cleaned


class TitleService:
    def __init__(self, bedrock: BedrockService) -> None:
        self._bedrock = bedrock

    async def generate(self, user_message: str, assistant_message: str) -> str | None:
        """Generate a title for the first exchange.

        Tries LLM generation first. On failure or empty response, falls back
        to a cleaned/truncated first user message. Returns None only if both
        produce empty strings. Never raises.
        """
        messages = [
            {
                "role": "user",
                "content": (
                    f"User message:\n{user_message}\n\n"
                    f"Assistant response:\n{assistant_message}"
                ),
            },
        ]
        try:
            result = await self._bedrock.converse(
                system_prompt=_TITLE_SYSTEM_PROMPT,
                messages=messages,
            )
            title = _sanitize(result.text)
            if title:
                return title
            logger.debug("LLM title generation returned empty -- using fallback")
        except BedrockServiceError as exc:
            logger.warning("Title generation failed (BedrockServiceError): %s", exc)
        except Exception as exc:
            logger.warning("Title generation failed (unexpected): %s", exc)

        return _fallback_title(user_message)
