"""Unit tests for BedrockService.

TDD cycle — these tests are written BEFORE the implementation.
They will fail until src/services/bedrock_service.py is implemented.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from botocore.exceptions import ClientError

from models import ConverseResult, ToolRequest
import services.bedrock_service as bedrock_module
from services.bedrock_service import BedrockService, BedrockServiceError


# ── TestBedrockServiceConverse ─────────────────────────────────────


def make_mock_converse_end_turn(text: str = "Here is the answer") -> MagicMock:
    """Return a mock client whose converse() returns a canned end_turn response."""
    mock_client = MagicMock()
    mock_client.converse.return_value = {
        "stopReason": "end_turn",
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": text}],
            }
        },
    }
    return mock_client


def make_mock_converse_tool_use(tool_requests: list[dict]) -> MagicMock:
    """Return a mock client whose converse() returns a canned tool_use response.

    tool_requests is a list of dicts with keys toolUseId, name, input.
    """
    mock_client = MagicMock()
    mock_client.converse.return_value = {
        "stopReason": "tool_use",
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"toolUse": tr} for tr in tool_requests],
            }
        },
    }
    return mock_client


@pytest.mark.asyncio
class TestBedrockServiceConverse:

    async def test_converse_end_turn_returns_converse_result_with_text(self):
        """converse() returns ConverseResult with stop_reason end_turn and the response text."""
        mock_client = make_mock_converse_end_turn("Here is the answer")
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Hello"}])

        assert isinstance(result, ConverseResult)
        assert result.stop_reason == "end_turn"
        assert result.text == "Here is the answer"

    async def test_converse_tool_use_returns_converse_result_with_tool_requests(self):
        """converse() returns ConverseResult with tool_requests when stop_reason is tool_use."""
        mock_client = make_mock_converse_tool_use([
            {"toolUseId": "toolu_01", "name": "get_patients_by_age", "input": {"min_age": 60}}
        ])
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Find patients"}])

        assert isinstance(result, ConverseResult)
        assert result.stop_reason == "tool_use"
        assert len(result.tool_requests) == 1
        tr = result.tool_requests[0]
        assert isinstance(tr, ToolRequest)
        assert tr.tool_use_id == "toolu_01"
        assert tr.name == "get_patients_by_age"
        assert tr.input == {"min_age": 60}

    async def test_converse_passes_tool_config_as_tool_config_kwarg(self):
        """converse() includes toolConfig in the Bedrock call when tool_config is provided."""
        mock_client = make_mock_converse_end_turn()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)
        tool_config = {"tools": [{"toolSpec": {"name": "my_tool"}}]}

        await service.converse("System.", [{"role": "user", "content": "Hi"}], tool_config=tool_config)

        call_kwargs = mock_client.converse.call_args.kwargs
        assert call_kwargs["toolConfig"] == tool_config

    async def test_converse_omits_tool_config_when_none(self):
        """converse() does not send toolConfig when tool_config=None."""
        mock_client = make_mock_converse_end_turn()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        await service.converse("System.", [{"role": "user", "content": "Hi"}])

        call_kwargs = mock_client.converse.call_args.kwargs
        assert "toolConfig" not in call_kwargs

    async def test_converse_preformatted_list_content_passes_through_unchanged(self):
        """converse() does not double-wrap messages that already have list content."""
        mock_client = make_mock_converse_end_turn()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        pre_formatted = [
            {"role": "user", "content": [{"toolResult": {"toolUseId": "toolu_01", "content": []}}]}
        ]
        await service.converse("System.", pre_formatted)

        sent = mock_client.converse.call_args.kwargs["messages"]
        assert sent[0]["content"] == [{"toolResult": {"toolUseId": "toolu_01", "content": []}}]

    async def test_converse_string_content_converted_to_list_format(self):
        """converse() wraps plain string content in [{"text": ...}] for Bedrock."""
        mock_client = make_mock_converse_end_turn()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        await service.converse("System.", [{"role": "user", "content": "plain text"}])

        sent = mock_client.converse.call_args.kwargs["messages"]
        assert sent[0]["content"] == [{"text": "plain text"}]

    async def test_converse_raises_on_unknown_stop_reason(self):
        """converse() raises BedrockServiceError for stop reasons other than end_turn/tool_use."""
        mock_client = MagicMock()
        mock_client.converse.return_value = {
            "stopReason": "max_tokens",
            "output": {"message": {"role": "assistant", "content": [{"text": "..."}]}},
        }
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        with pytest.raises(BedrockServiceError):
            await service.converse("System.", [{"role": "user", "content": "Hi"}])

    async def test_converse_end_turn_with_empty_content_returns_empty_text(self):
        """converse() returns ConverseResult(text="") when end_turn has no text blocks."""
        mock_client = MagicMock()
        mock_client.converse.return_value = {
            "stopReason": "end_turn",
            "output": {"message": {"role": "assistant", "content": []}},
        }
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert isinstance(result, ConverseResult)
        assert result.stop_reason == "end_turn"
        assert result.text == ""

    async def test_converse_raw_message_preserved_in_result(self):
        """converse() stores the full assistant message dict in raw_message."""
        raw_content = [
            {"text": "Let me check..."},
            {"toolUse": {"toolUseId": "toolu_01", "name": "get_patients_by_age", "input": {}}},
        ]
        mock_client = MagicMock()
        mock_client.converse.return_value = {
            "stopReason": "tool_use",
            "output": {"message": {"role": "assistant", "content": raw_content}},
        }
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert result.raw_message == {"role": "assistant", "content": raw_content}

class TestBedrockServiceClientConfig:

    def test_default_client_uses_timeout_config(self):
        """BedrockService creates its boto3 client with connect and read timeouts."""
        with patch("services.bedrock_service.boto3.client") as mock_boto:
            mock_boto.return_value = MagicMock()
            BedrockService(region="us-east-1", model_id="test-model")

        call_kwargs = mock_boto.call_args.kwargs
        cfg = call_kwargs.get("config")
        assert cfg is not None, "Expected a botocore Config to be passed to boto3.client"
        assert cfg.connect_timeout == 5
        assert cfg.read_timeout == 60


# ── TestBedrockServiceThrottleRetry ──────────────────────────────


def _make_client_error(code: str, message: str = "error") -> ClientError:
    """Build a botocore ClientError with the given error code."""
    return ClientError({"Error": {"Code": code, "Message": message}}, "Converse")


_END_TURN_RESPONSE = {
    "stopReason": "end_turn",
    "output": {"message": {"role": "assistant", "content": [{"text": "OK"}]}},
    "usage": {"inputTokens": 12, "outputTokens": 5},
}


@pytest.mark.asyncio
class TestBedrockServiceThrottleRetry:

    @patch("services.bedrock_service.asyncio.sleep", new_callable=AsyncMock)
    async def test_converse_retries_on_throttling_then_succeeds(self, mock_sleep):
        """Throttling on first attempt retries and succeeds on second."""
        mock_client = MagicMock()
        mock_client.converse.side_effect = [
            _make_client_error("ThrottlingException"),
            _END_TURN_RESPONSE,
        ]
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert result.stop_reason == "end_turn"
        assert result.text == "OK"
        assert mock_client.converse.call_count == 2
        mock_sleep.assert_awaited_once()
        # Jittered delay should be in [0, base_delay * 2^0] = [0, 1.0]
        actual_delay = mock_sleep.call_args.args[0]
        assert 0 <= actual_delay <= 1.0

    @patch("services.bedrock_service.asyncio.sleep", new_callable=AsyncMock)
    async def test_converse_raises_after_all_retries_exhausted(self, mock_sleep):
        """Raises BedrockServiceError after all retry attempts are throttled."""
        mock_client = MagicMock()
        mock_client.converse.side_effect = [
            _make_client_error("ThrottlingException"),
            _make_client_error("ThrottlingException"),
            _make_client_error("ThrottlingException"),
        ]
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError, match="throttled after 3 retries"):
            await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert mock_client.converse.call_count == 3
        assert mock_sleep.await_count == 2  # sleeps between attempts 1→2 and 2→3

    async def test_converse_does_not_retry_on_access_denied(self):
        """AccessDeniedException raises immediately without retry."""
        mock_client = MagicMock()
        mock_client.converse.side_effect = _make_client_error("AccessDeniedException")
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError):
            await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert mock_client.converse.call_count == 1

    async def test_converse_does_not_retry_on_validation_error(self):
        """ValidationException raises immediately without retry."""
        mock_client = MagicMock()
        mock_client.converse.side_effect = _make_client_error("ValidationException")
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError):
            await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert mock_client.converse.call_count == 1


@pytest.mark.asyncio
class TestBedrockServiceObservability:

    async def test_converse_success_emits_duration_retry_and_token_metrics(self, monkeypatch):
        """Successful converse emits completion event and stage-level metrics."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(bedrock_module, "emit_event", event_spy)
        monkeypatch.setattr(bedrock_module, "emit_metric", metric_spy)
        monkeypatch.setattr(bedrock_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(bedrock_module, "stage_timer_elapsed_ms", lambda _start: 42.0)

        mock_client = MagicMock()
        mock_client.converse.return_value = _END_TURN_RESPONSE
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert result.stop_reason == "end_turn"
        metric_names = [c.args[0] for c in metric_spy.call_args_list if c.args]
        assert "orchestrator.bedrock.duration_ms" in metric_names
        assert "orchestrator.bedrock.retry_count" in metric_names
        assert metric_names.count("orchestrator.bedrock.tokens_total") == 2

        token_metrics = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.tokens_total"
        ]
        assert len(token_metrics) == 2
        directions = {call.kwargs["dimensions"]["direction"] for call in token_metrics}
        assert directions == {"input", "output"}
        for call in token_metrics:
            assert set(call.kwargs["dimensions"].keys()) == {"stage", "direction"}
            assert "model_id" not in call.kwargs["dimensions"]
            assert isinstance(call.kwargs["fields"]["usage_present"], bool)
            assert "model_id" in call.kwargs["fields"]

        completed_events = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.converse.completed"
        ]
        assert completed_events
        event_fields = completed_events[-1].kwargs["fields"]
        assert event_fields["duration_ms"] >= 0
        assert event_fields["status"] == "success"
        assert event_fields["stage"] == "bedrock.converse"

    async def test_converse_error_emits_error_event_and_metric(self, monkeypatch):
        """ClientError non-throttle path emits error telemetry before raising."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(bedrock_module, "emit_event", event_spy)
        monkeypatch.setattr(bedrock_module, "emit_metric", metric_spy)
        monkeypatch.setattr(bedrock_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(bedrock_module, "stage_timer_elapsed_ms", lambda _start: 17.0)

        mock_client = MagicMock()
        mock_client.converse.side_effect = _make_client_error("AccessDeniedException")
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError):
            await service.converse("System.", [{"role": "user", "content": "Hi"}])

        completed_events = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.converse.completed"
        ]
        assert completed_events
        fields = completed_events[-1].kwargs["fields"]
        assert fields["duration_ms"] >= 0
        assert fields["stage"] == "bedrock.converse"
        assert fields["status"] == "error"
        assert fields["error_class"] == "BedrockServiceError"

        duration_metrics = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.duration_ms"
        ]
        assert duration_metrics
        dims = duration_metrics[-1].kwargs["dimensions"]
        assert dims["status"] == "error"

    async def test_converse_unexpected_stop_reason_emits_single_error_completion(self, monkeypatch):
        """Unexpected stop reason should emit one completion event with error status only."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(bedrock_module, "emit_event", event_spy)
        monkeypatch.setattr(bedrock_module, "emit_metric", metric_spy)
        monkeypatch.setattr(bedrock_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(bedrock_module, "stage_timer_elapsed_ms", lambda _start: 31.0)

        mock_client = MagicMock()
        mock_client.converse.return_value = {
            "stopReason": "max_tokens",
            "output": {"message": {"role": "assistant", "content": [{"text": "..."}]}},
            "usage": {"inputTokens": 0, "outputTokens": 0},
        }
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        with pytest.raises(BedrockServiceError, match="Unexpected stop_reason"):
            await service.converse("System.", [{"role": "user", "content": "Hi"}])

        completion_events = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.converse.completed"
        ]
        assert len(completion_events) == 1
        completion_fields = completion_events[0].kwargs["fields"]
        assert completion_fields["stage"] == "bedrock.converse"
        assert completion_fields["status"] == "error"
        assert completion_fields["duration_ms"] >= 0
        assert completion_fields["error_class"] == "BedrockServiceError"

        duration_metrics = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.duration_ms"
        ]
        assert len(duration_metrics) == 1
        assert duration_metrics[0].kwargs["dimensions"]["status"] == "error"

    async def test_converse_emits_zero_token_metrics_when_usage_missing(self, monkeypatch):
        """Token metrics should still emit with zero values when usage block is absent."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(bedrock_module, "emit_event", event_spy)
        monkeypatch.setattr(bedrock_module, "emit_metric", metric_spy)
        monkeypatch.setattr(bedrock_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(bedrock_module, "stage_timer_elapsed_ms", lambda _start: 12.0)

        mock_client = MagicMock()
        mock_client.converse.return_value = {
            "stopReason": "end_turn",
            "output": {"message": {"role": "assistant", "content": [{"text": "OK"}]}},
        }
        service = BedrockService(region="us-east-1", model_id="test", client=mock_client)

        result = await service.converse("System.", [{"role": "user", "content": "Hi"}])

        assert result.stop_reason == "end_turn"
        token_metrics = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.bedrock.tokens_total"
        ]
        assert len(token_metrics) == 2
        assert token_metrics[0].args[1] == 0
        assert token_metrics[1].args[1] == 0
        for call in token_metrics:
            assert set(call.kwargs["dimensions"].keys()) == {"stage", "direction"}
            assert "model_id" not in call.kwargs["dimensions"]
            assert isinstance(call.kwargs["fields"]["usage_present"], bool)
            assert "model_id" in call.kwargs["fields"]
        assert token_metrics[0].kwargs["fields"]["usage_present"] is False
        assert token_metrics[1].kwargs["fields"]["usage_present"] is False
