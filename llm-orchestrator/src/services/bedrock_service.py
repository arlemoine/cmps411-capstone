"""Bedrock LLM service — invokes Claude via the AWS Bedrock Converse API."""

import asyncio
import logging
import random

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from models import ConverseResult, ToolRequest

logger = logging.getLogger("orchestrator.bedrock")

_BEDROCK_CONFIG = Config(connect_timeout=5, read_timeout=60)

_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 1.0  # seconds; full jitter over [0, base * 2^attempt]


class BedrockServiceError(Exception):
    """Raised when the Bedrock Converse API call fails or returns unexpected data."""


class BedrockService:
    """Thin async wrapper around the boto3 bedrock-runtime converse API."""

    def __init__(self, region: str, model_id: str, client=None) -> None:
        self._model_id = model_id
        self._client = client or boto3.client(
            "bedrock-runtime", region_name=region, config=_BEDROCK_CONFIG
        )

    async def converse(
        self,
        system_prompt: str,
        messages: list[dict],
        tool_config: dict | None = None,
    ) -> ConverseResult:
        """Invoke Claude with optional tool definitions and return a ConverseResult.

        This method handles tool_use stop reasons and preserves
        the raw assistant message for multi-turn tool conversations. Messages may
        contain pre-formatted Bedrock content blocks (tool_use, tool_result) in
        addition to simple ``{role, content: str}`` format.

        Args:
            system_prompt: Instructions shaping model behaviour.
            messages: Conversation history. Simple string content is auto-converted
                      to Bedrock list format. Pre-formatted content lists pass through.
            tool_config: Bedrock toolConfig dict. If None, toolConfig is not sent.

        Returns:
            ConverseResult with stop_reason, text (if end_turn), tool_requests
            (if tool_use), and raw_message for conversation threading.

        Raises:
            BedrockServiceError: If the API call fails or the response is malformed.
        """
        bedrock_messages = []
        for msg in messages:
            content = msg["content"]
            if isinstance(content, str):
                bedrock_messages.append({"role": msg["role"], "content": [{"text": content}]})
            else:
                # Already in Bedrock format (list of content blocks) — pass through
                bedrock_messages.append({"role": msg["role"], "content": content})

        kwargs: dict = {
            "modelId": self._model_id,
            "system": [{"text": system_prompt}],
            "messages": bedrock_messages,
        }
        if tool_config is not None:
            kwargs["toolConfig"] = tool_config

        last_exc: ClientError | None = None
        for attempt in range(_MAX_RETRIES):
            try:
                response = await asyncio.to_thread(self._client.converse, **kwargs)
                break
            except ClientError as exc:
                error_code = exc.response["Error"]["Code"]
                if error_code != "ThrottlingException":
                    raise BedrockServiceError(f"Bedrock API error: {exc}") from exc
                last_exc = exc
                if attempt < _MAX_RETRIES - 1:
                    max_delay = _RETRY_BASE_DELAY * (2 ** attempt)
                    delay = random.uniform(0, max_delay)
                    logger.warning(
                        "Bedrock throttled (attempt %d/%d), retrying in %.1fs",
                        attempt + 1, _MAX_RETRIES, delay,
                    )
                    await asyncio.sleep(delay)
        else:
            raise BedrockServiceError(
                f"Bedrock throttled after {_MAX_RETRIES} retries"
            ) from last_exc

        try:
            stop_reason = response["stopReason"]
            message = response["output"]["message"]
        except KeyError as exc:
            raise BedrockServiceError(f"Unexpected Bedrock response format: {exc}") from exc

        if stop_reason == "end_turn":
            text_parts = [
                block["text"]
                for block in message.get("content", [])
                if "text" in block
            ]
            text = "\n".join(text_parts)
            return ConverseResult(stop_reason="end_turn", text=text, raw_message=message)

        if stop_reason == "tool_use":
            tool_requests = [
                ToolRequest(
                    tool_use_id=block["toolUse"]["toolUseId"],
                    name=block["toolUse"]["name"],
                    input=block["toolUse"].get("input", {}),
                )
                for block in message.get("content", [])
                if "toolUse" in block
            ]
            if not tool_requests:
                raise BedrockServiceError("Bedrock returned tool_use with no toolUse blocks")
            return ConverseResult(
                stop_reason="tool_use",
                tool_requests=tool_requests,
                raw_message=message,
            )

        raise BedrockServiceError(f"Unexpected stop_reason: {stop_reason!r}")
