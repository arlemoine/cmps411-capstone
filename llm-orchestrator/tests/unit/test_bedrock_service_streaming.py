"""Unit tests for BedrockService.converse_streaming() and _iter_stream_events()."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from botocore.exceptions import ClientError

from models import ConverseResult, ToolRequest
import services.bedrock_service as bedrock_module
from services.bedrock_service import BedrockService, BedrockServiceError


# ── Helpers ───────────────────────────────────────────────────────


def make_mock_stream_client(events: list[dict]) -> MagicMock:
    """Mock boto3 client whose converse_stream() returns canned events."""
    mock_client = MagicMock()
    mock_client.converse_stream.return_value = {"stream": iter(events)}
    return mock_client


def text_stream_events(chunks: list[str]) -> list[dict]:
    """Complete event sequence for a text-only end_turn response."""
    return [
        {"contentBlockStart": {"contentBlockIndex": 0, "start": {}}},
        *[{"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": c}}} for c in chunks],
        {"contentBlockStop": {"contentBlockIndex": 0}},
        {"messageStop": {"stopReason": "end_turn"}},
    ]


def tool_stream_events(tool_use_id: str, name: str, input_dict: dict) -> list[dict]:
    """Complete event sequence for a single-tool tool_use response."""
    return [
        {"contentBlockStart": {"contentBlockIndex": 0,
            "start": {"toolUse": {"toolUseId": tool_use_id, "name": name}}}},
        {"contentBlockDelta": {"contentBlockIndex": 0,
            "delta": {"toolUse": {"input": json.dumps(input_dict)}}}},
        {"contentBlockStop": {"contentBlockIndex": 0}},
        {"messageStop": {"stopReason": "tool_use"}},
    ]


def _make_client_error(code: str, message: str = "error") -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": message}}, "ConverseStream")


# ── Tests ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestConverseStreaming:

    async def test_converse_streaming_on_text_delta_called_per_chunk(self):
        """on_text_delta is called once per text chunk in the stream."""
        chunks = ["Hello", " world", "!"]
        mock_client = make_mock_stream_client(text_stream_events(chunks))
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        received: list[str] = []
        await service.converse_streaming(
            "System.", [{"role": "user", "content": "Hi"}],
            on_text_delta=received.append,
        )

        assert received == chunks

    async def test_converse_streaming_end_turn_returns_correct_converse_result(self):
        """end_turn stream returns ConverseResult(stop_reason='end_turn', text=joined chunks)."""
        mock_client = make_mock_stream_client(text_stream_events(["The answer ", "is 42."]))
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

        assert isinstance(result, ConverseResult)
        assert result.stop_reason == "end_turn"
        assert result.text == "The answer is 42."

    async def test_converse_streaming_tool_use_returns_correct_converse_result(self):
        """tool_use stream returns ConverseResult with correct ToolRequest."""
        events = tool_stream_events("toolu_01", "get_patients_by_age", {"min_age": 65})
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse_streaming("System.", [{"role": "user", "content": "Find"}])

        assert isinstance(result, ConverseResult)
        assert result.stop_reason == "tool_use"
        assert len(result.tool_requests) == 1
        tr = result.tool_requests[0]
        assert isinstance(tr, ToolRequest)
        assert tr.tool_use_id == "toolu_01"
        assert tr.name == "get_patients_by_age"
        assert tr.input == {"min_age": 65}

    async def test_converse_streaming_on_tool_block_start_fires_before_contentblockstop(self):
        """on_tool_block_start fires at contentBlockStart, before the block is assembled."""
        events = [
            {"contentBlockStart": {"contentBlockIndex": 0,
                "start": {"toolUse": {"toolUseId": "toolu_01", "name": "get_all_patients"}}}},
            {"contentBlockDelta": {"contentBlockIndex": 0,
                "delta": {"toolUse": {"input": "{}"}}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": "tool_use"}},
        ]
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        tool_starts: list[tuple[str, str]] = []
        await service.converse_streaming(
            "System.", [{"role": "user", "content": "Hi"}],
            on_tool_block_start=lambda id_, name: tool_starts.append((id_, name)),
        )

        assert tool_starts == [("toolu_01", "get_all_patients")]

    async def test_converse_streaming_preamble_text_then_tool_use(self):
        """Text delta fires for preamble; result is still tool_use."""
        events = [
            # Preamble text block at index 0
            {"contentBlockStart": {"contentBlockIndex": 0, "start": {}}},
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "Let me check..."}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            # Tool block at index 1
            {"contentBlockStart": {"contentBlockIndex": 1,
                "start": {"toolUse": {"toolUseId": "toolu_02", "name": "search_clinical_documents"}}}},
            {"contentBlockDelta": {"contentBlockIndex": 1,
                "delta": {"toolUse": {"input": json.dumps({"query": "hypertension"})}}}},
            {"contentBlockStop": {"contentBlockIndex": 1}},
            {"messageStop": {"stopReason": "tool_use"}},
        ]
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        text_chunks: list[str] = []
        result = await service.converse_streaming(
            "System.", [{"role": "user", "content": "Hi"}],
            on_text_delta=text_chunks.append,
        )

        assert text_chunks == ["Let me check..."]
        assert result.stop_reason == "tool_use"
        assert len(result.tool_requests) == 1
        assert result.tool_requests[0].name == "search_clinical_documents"

    async def test_converse_streaming_multiple_tool_blocks_both_in_tool_requests(self):
        """Two tool blocks in one response both appear in tool_requests."""
        events = [
            {"contentBlockStart": {"contentBlockIndex": 0,
                "start": {"toolUse": {"toolUseId": "toolu_01", "name": "get_all_patients"}}}},
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"toolUse": {"input": "{}"}}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"contentBlockStart": {"contentBlockIndex": 1,
                "start": {"toolUse": {"toolUseId": "toolu_02", "name": "get_patients_by_age"}}}},
            {"contentBlockDelta": {"contentBlockIndex": 1,
                "delta": {"toolUse": {"input": json.dumps({"min_age": 40})}}}},
            {"contentBlockStop": {"contentBlockIndex": 1}},
            {"messageStop": {"stopReason": "tool_use"}},
        ]
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

        assert result.stop_reason == "tool_use"
        assert len(result.tool_requests) == 2
        names = {tr.name for tr in result.tool_requests}
        assert names == {"get_all_patients", "get_patients_by_age"}

    async def test_converse_streaming_raw_message_reconstructed_in_index_order(self):
        """raw_message content blocks are in ascending contentBlockIndex order."""
        events = [
            # Text at index 0
            {"contentBlockStart": {"contentBlockIndex": 0, "start": {}}},
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "Preamble"}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            # Tool at index 1
            {"contentBlockStart": {"contentBlockIndex": 1,
                "start": {"toolUse": {"toolUseId": "toolu_01", "name": "get_all_patients"}}}},
            {"contentBlockDelta": {"contentBlockIndex": 1, "delta": {"toolUse": {"input": "{}"}}}},
            {"contentBlockStop": {"contentBlockIndex": 1}},
            {"messageStop": {"stopReason": "tool_use"}},
        ]
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

        content = result.raw_message["content"]
        assert len(content) == 2
        assert "text" in content[0]      # index 0 — text
        assert "toolUse" in content[1]   # index 1 — tool

    async def test_converse_streaming_malformed_tool_json_raises_bedrock_service_error(self):
        """D3: BedrockServiceError raised for non-parseable tool input JSON."""
        events = [
            {"contentBlockStart": {"contentBlockIndex": 0,
                "start": {"toolUse": {"toolUseId": "toolu_01", "name": "get_all_patients"}}}},
            # Deliberately malformed JSON
            {"contentBlockDelta": {"contentBlockIndex": 0,
                "delta": {"toolUse": {"input": "{not valid json"}}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": "tool_use"}},
        ]
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError, match="Malformed tool input JSON"):
            await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

    @patch("services.bedrock_service.asyncio.sleep", new_callable=AsyncMock)
    async def test_converse_streaming_retries_on_throttling(self, mock_sleep):
        """ThrottlingException on first attempt retries and succeeds on second."""
        chunks = ["OK"]
        good_response = {"stream": iter(text_stream_events(chunks))}

        mock_client = MagicMock()
        mock_client.converse_stream.side_effect = [
            _make_client_error("ThrottlingException"),
            good_response,
        ]
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

        assert result.stop_reason == "end_turn"
        assert result.text == "OK"
        assert mock_client.converse_stream.call_count == 2
        mock_sleep.assert_awaited_once()

    async def test_converse_streaming_non_throttle_clienterror_raises_immediately(self):
        """AccessDeniedException raises immediately as BedrockServiceError without retry."""
        mock_client = MagicMock()
        mock_client.converse_stream.side_effect = _make_client_error("AccessDeniedException")
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError, match="Bedrock API error"):
            await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

        assert mock_client.converse_stream.call_count == 1

    async def test_converse_streaming_mid_stream_error_raises_bedrock_service_error(self):
        """An exception raised inside the stream drain raises BedrockServiceError."""
        def _bad_iter():
            yield {"contentBlockStart": {"contentBlockIndex": 0, "start": {}}}
            raise RuntimeError("connection reset")

        mock_client = MagicMock()
        mock_client.converse_stream.return_value = {"stream": _bad_iter()}
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError, match="Bedrock stream error"):
            await service.converse_streaming("System.", [{"role": "user", "content": "Hi"}])

    async def test_converse_streaming_text_delta_without_prior_contentblockstart(self):
        """Bedrock omits contentBlockStart for the first text block in practice.

        Text deltas arriving for an unknown block index must not be silently
        dropped. This is the exact event sequence the real Bedrock API emits:
        messageStart → contentBlockDelta → ... → messageStop (no contentBlockStart).

        Regression guard: this test would have failed before the auto-init fix
        in bedrock_service.py and passes after it.
        """
        events = [
            # No contentBlockStart — Bedrock goes directly to delta for index 0
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "Hello"}}},
            {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": " world"}}},
            {"contentBlockStop": {"contentBlockIndex": 0}},
            {"messageStop": {"stopReason": "end_turn"}},
        ]
        received: list[str] = []
        mock_client = make_mock_stream_client(events)
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse_streaming(
            "System.", [{"role": "user", "content": [{"text": "hi"}]}],
            on_text_delta=received.append,
        )

        assert received == ["Hello", " world"]
        assert result.text == "Hello world"
        assert result.stop_reason == "end_turn"
