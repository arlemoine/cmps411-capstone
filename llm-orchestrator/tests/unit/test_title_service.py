"""Unit tests for TitleService.

BedrockService is mocked — no real Bedrock calls.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from models import ConverseResult
from services.bedrock_service import BedrockServiceError
from services.title_service import TitleService, _fallback_title, _sanitize

USER_MSG = "What medications is patient 1 taking?"
ASSISTANT_MSG = "Patient 1 is taking lisinopril and metformin."


def _make_bedrock(text: str = "Patient 1 Medications") -> MagicMock:
    bedrock = MagicMock()
    bedrock.converse = AsyncMock(
        return_value=ConverseResult(stop_reason="end_turn", text=text)
    )
    return bedrock


def _make_svc(text: str = "Patient 1 Medications") -> TitleService:
    return TitleService(bedrock=_make_bedrock(text))


# ─────────────────────────────────────────────────────────────────────────────
# TitleService.generate — happy path
# ─────────────────────────────────────────────────────────────────────────────


class TestTitleServiceGenerate:

    @pytest.mark.asyncio
    async def test_returns_llm_title_on_success(self):
        svc = _make_svc("Patient 1 Medications")
        result = await svc.generate(USER_MSG, ASSISTANT_MSG)
        assert result == "Patient 1 Medications"

    @pytest.mark.asyncio
    async def test_passes_user_and_assistant_messages_to_bedrock(self):
        bedrock = _make_bedrock("Some Title")
        svc = TitleService(bedrock=bedrock)
        await svc.generate("user query", "assistant answer")
        call_kwargs = bedrock.converse.call_args.kwargs
        messages = call_kwargs["messages"]
        assert len(messages) == 1
        assert "user query" in messages[0]["content"]
        assert "assistant answer" in messages[0]["content"]


# ─────────────────────────────────────────────────────────────────────────────
# TitleService.generate — fallback on LLM failure
# ─────────────────────────────────────────────────────────────────────────────


class TestTitleServiceFallback:

    @pytest.mark.asyncio
    async def test_falls_back_to_user_message_on_bedrock_service_error(self):
        bedrock = MagicMock()
        bedrock.converse = AsyncMock(side_effect=BedrockServiceError("throttled"))
        svc = TitleService(bedrock=bedrock)
        result = await svc.generate(USER_MSG, ASSISTANT_MSG)
        assert result == USER_MSG  # short enough to not be truncated

    @pytest.mark.asyncio
    async def test_falls_back_to_user_message_on_unexpected_error(self):
        bedrock = MagicMock()
        bedrock.converse = AsyncMock(side_effect=RuntimeError("network error"))
        svc = TitleService(bedrock=bedrock)
        result = await svc.generate(USER_MSG, ASSISTANT_MSG)
        assert result == USER_MSG

    @pytest.mark.asyncio
    async def test_falls_back_to_user_message_on_empty_llm_response(self):
        svc = _make_svc("")
        result = await svc.generate(USER_MSG, ASSISTANT_MSG)
        assert result == USER_MSG

    @pytest.mark.asyncio
    async def test_falls_back_to_user_message_on_whitespace_llm_response(self):
        svc = _make_svc("   \n  ")
        result = await svc.generate(USER_MSG, ASSISTANT_MSG)
        assert result == USER_MSG

    @pytest.mark.asyncio
    async def test_returns_none_when_both_llm_and_user_message_empty(self):
        svc = _make_svc("")
        result = await svc.generate("", ASSISTANT_MSG)
        assert result is None


# ─────────────────────────────────────────────────────────────────────────────
# _fallback_title — unit tests
# ─────────────────────────────────────────────────────────────────────────────


class TestFallbackTitle:

    def test_returns_short_message_unchanged(self):
        assert _fallback_title("Short query") == "Short query"

    def test_truncates_long_message_with_ellipsis(self):
        long_msg = "A" * 80
        result = _fallback_title(long_msg)
        assert result is not None
        assert len(result) == 60
        assert result.endswith("...")

    def test_returns_none_for_empty_string(self):
        assert _fallback_title("") is None

    def test_returns_none_for_whitespace_only(self):
        assert _fallback_title("   ") is None

    def test_strips_leading_trailing_whitespace(self):
        assert _fallback_title("  hello  ") == "hello"

    def test_message_exactly_at_limit_not_truncated(self):
        msg = "A" * 60
        assert _fallback_title(msg) == msg

    def test_message_one_over_limit_truncated(self):
        msg = "A" * 61
        result = _fallback_title(msg)
        assert result is not None
        assert len(result) == 60
        assert result.endswith("...")


# ─────────────────────────────────────────────────────────────────────────────
# _sanitize — unit tests
# ─────────────────────────────────────────────────────────────────────────────


class TestSanitize:

    def test_strips_surrounding_double_quotes(self):
        assert _sanitize('"Patient Discussion"') == "Patient Discussion"

    def test_strips_surrounding_single_quotes(self):
        assert _sanitize("'Blood Pressure'") == "Blood Pressure"

    def test_strips_surrounding_curly_quotes(self):
        assert _sanitize("“Diabetes Overview”") == "Diabetes Overview"

    def test_strips_trailing_period(self):
        assert _sanitize("Patient Summary.") == "Patient Summary"

    def test_strips_trailing_question_mark(self):
        assert _sanitize("Blood Pressure Query?") == "Blood Pressure Query"

    def test_strips_trailing_comma(self):
        assert _sanitize("Labs, Vitals,") == "Labs, Vitals"

    def test_strips_leading_and_trailing_whitespace(self):
        assert _sanitize("  Patient BP  ") == "Patient BP"

    def test_db_safety_net_truncates_at_255(self):
        long_text = "A" * 300
        result = _sanitize(long_text)
        assert len(result) == 255

    def test_returns_empty_string_for_quotes_only(self):
        assert _sanitize('""') == ""

    def test_passthrough_clean_title(self):
        assert _sanitize("Patient 1 Medication Review") == "Patient 1 Medication Review"
