"""Unit tests for BedrockService.

TDD cycle — these tests are written BEFORE the implementation.
They will fail until src/services/bedrock_service.py is implemented.
"""

import pytest
from unittest.mock import MagicMock, patch
from botocore.config import Config
from botocore.exceptions import ClientError

from services.bedrock_service import BedrockService, BedrockServiceError


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_mock_client(response_text: str = "Test response") -> MagicMock:
    """Return a mock boto3 bedrock-runtime client with a canned converse response."""
    mock_client = MagicMock()
    mock_client.converse.return_value = {
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": response_text}],
            }
        },
        "stopReason": "end_turn",
    }
    return mock_client


# ── Tests ─────────────────────────────────────────────────────────────────────


class TestBedrockServiceInvoke:

    async def test_invoke_returns_text_response(self):
        """invoke() extracts and returns the text content from the Bedrock response."""
        mock_client = make_mock_client("Hello from Bedrock.")
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        result = await service.invoke("You are helpful.", [{"role": "user", "content": "Hi"}])

        assert result == "Hello from Bedrock."

    async def test_invoke_passes_correct_model_id(self):
        """invoke() passes the model ID configured at construction time to converse()."""
        mock_client = make_mock_client()
        service = BedrockService(region="us-east-1", model_id="my-model-id", client=mock_client)

        await service.invoke("System prompt.", [{"role": "user", "content": "Hello"}])

        call_kwargs = mock_client.converse.call_args.kwargs
        assert call_kwargs["modelId"] == "my-model-id"

    async def test_invoke_formats_messages_correctly(self):
        """invoke() converts {role, content} dicts to Bedrock's content-list format."""
        mock_client = make_mock_client()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        await service.invoke(
            "You are a health assistant.",
            [{"role": "user", "content": "What is diabetes?"}],
        )

        call_kwargs = mock_client.converse.call_args.kwargs
        assert call_kwargs["messages"] == [
            {"role": "user", "content": [{"text": "What is diabetes?"}]}
        ]

    async def test_invoke_formats_multi_turn_history(self):
        """invoke() formats an alternating user/assistant conversation correctly."""
        mock_client = make_mock_client()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        history = [
            {"role": "user", "content": "First question"},
            {"role": "assistant", "content": "First answer"},
            {"role": "user", "content": "Follow-up question"},
        ]
        await service.invoke("System.", history)

        expected = [
            {"role": "user", "content": [{"text": "First question"}]},
            {"role": "assistant", "content": [{"text": "First answer"}]},
            {"role": "user", "content": [{"text": "Follow-up question"}]},
        ]
        assert mock_client.converse.call_args.kwargs["messages"] == expected

    async def test_invoke_passes_system_prompt(self):
        """invoke() wraps the system prompt in Bedrock's system list format."""
        mock_client = make_mock_client()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        await service.invoke("Be helpful and concise.", [{"role": "user", "content": "Hi"}])

        call_kwargs = mock_client.converse.call_args.kwargs
        assert call_kwargs["system"] == [{"text": "Be helpful and concise."}]

    async def test_invoke_raises_bedrock_service_error_on_client_error(self):
        """invoke() wraps botocore ClientError in BedrockServiceError."""
        mock_client = MagicMock()
        mock_client.converse.side_effect = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "Converse",
        )
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        with pytest.raises(BedrockServiceError):
            await service.invoke("System.", [{"role": "user", "content": "Hello"}])

    async def test_invoke_raises_on_missing_response_text(self):
        """invoke() raises BedrockServiceError when the response has no text content."""
        mock_client = MagicMock()
        mock_client.converse.return_value = {
            "output": {"message": {"role": "assistant", "content": []}}
        }
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        with pytest.raises(BedrockServiceError):
            await service.invoke("System.", [{"role": "user", "content": "Hello"}])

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

    async def test_invoke_strips_sources_from_history_messages(self):
        """invoke() ignores 'sources' keys in history — Bedrock only needs role+content."""
        mock_client = make_mock_client()
        service = BedrockService(region="us-east-1", model_id="test-model", client=mock_client)

        history_with_sources = [
            {"role": "user", "content": "What drugs interact with warfarin?"},
            {
                "role": "assistant",
                "content": "Several drugs interact with warfarin.",
                "sources": [{"citation": "[1]", "type": "rag"}],
            },
        ]
        await service.invoke("System.", history_with_sources)

        sent_messages = mock_client.converse.call_args.kwargs["messages"]
        for msg in sent_messages:
            assert "sources" not in msg
            assert isinstance(msg["content"], list)
