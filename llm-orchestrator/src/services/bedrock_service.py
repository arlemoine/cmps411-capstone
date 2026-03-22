"""Bedrock LLM service — invokes Claude via the AWS Bedrock Converse API."""

import asyncio
import logging
import random

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from models import ConverseResult, ToolRequest
from observability import (
    ObservabilityConfig,
    emit_event,
    emit_metric,
    stage_timer_elapsed_ms,
    stage_timer_start,
)

logger = logging.getLogger("orchestrator.bedrock")

_BEDROCK_CONFIG = Config(connect_timeout=5, read_timeout=60)

_MAX_RETRIES = 3
_RETRY_BASE_DELAY = 1.0  # seconds; full jitter over [0, base * 2^attempt]


class BedrockServiceError(Exception):
    """Raised when the Bedrock Converse API call fails or returns unexpected data."""


class BedrockService:
    """Thin async wrapper around the boto3 bedrock-runtime converse API."""

    def __init__(
        self,
        region: str,
        model_id: str,
        client=None,
        obs_config: ObservabilityConfig | None = None,
    ) -> None:
        self._model_id = model_id
        self._client = client or boto3.client(
            "bedrock-runtime", region_name=region, config=_BEDROCK_CONFIG
        )
        self._obs_config = obs_config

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
        stage_name = "bedrock.converse"
        call_start = stage_timer_start()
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
        retry_count = 0
        for attempt in range(_MAX_RETRIES):
            try:
                response = await asyncio.to_thread(self._client.converse, **kwargs)
                break
            except ClientError as exc:
                error_code = exc.response["Error"]["Code"]
                if error_code != "ThrottlingException":
                    duration_ms = stage_timer_elapsed_ms(call_start)
                    emit_event(
                        "orchestrator.bedrock.converse.completed",
                        fields={
                            "stage": stage_name,
                            "status": "error",
                            "duration_ms": round(duration_ms, 3),
                            "model_id": self._model_id,
                            "attempt": attempt + 1,
                            "retry_count": retry_count,
                            "error_class": "BedrockServiceError",
                            "error_code": error_code,
                        },
                        level="error",
                        config=self._obs_config,
                    )
                    emit_metric(
                        "orchestrator.bedrock.duration_ms",
                        duration_ms,
                        unit="Milliseconds",
                        dimensions={
                            "stage": stage_name,
                            "status": "error",
                            "error_class": "BedrockServiceError",
                        },
                        fields={
                            "model_id": self._model_id,
                            "attempt": attempt + 1,
                            "retry_count": retry_count,
                            "error_code": error_code,
                        },
                        config=self._obs_config,
                    )
                    emit_metric(
                        "orchestrator.bedrock.retry_count",
                        retry_count,
                        unit="Count",
                        dimensions={"stage": stage_name, "status": "error"},
                        fields={"model_id": self._model_id},
                        config=self._obs_config,
                    )
                    raise BedrockServiceError(f"Bedrock API error: {exc}") from exc
                last_exc = exc
                if attempt < _MAX_RETRIES - 1:
                    retry_count += 1
                    max_delay = _RETRY_BASE_DELAY * (2 ** attempt)
                    delay = random.uniform(0, max_delay)
                    logger.warning(
                        "Bedrock throttled (attempt %d/%d), retrying in %.1fs",
                        attempt + 1, _MAX_RETRIES, delay,
                    )
                    emit_event(
                        "orchestrator.bedrock.converse.retry",
                        fields={
                            "stage": stage_name,
                            "status": "retry",
                            "model_id": self._model_id,
                            "retry_attempt": retry_count,
                            "retry_delay_ms": round(delay * 1000.0, 3),
                            "error_code": error_code,
                        },
                        level="warning",
                        config=self._obs_config,
                    )
                    await asyncio.sleep(delay)
        else:
            duration_ms = stage_timer_elapsed_ms(call_start)
            emit_event(
                "orchestrator.bedrock.converse.completed",
                fields={
                    "stage": stage_name,
                    "status": "error",
                    "duration_ms": round(duration_ms, 3),
                    "model_id": self._model_id,
                    "retry_count": retry_count,
                    "error_class": "BedrockServiceError",
                    "error_code": "ThrottlingException",
                },
                level="error",
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={
                    "stage": stage_name,
                    "status": "error",
                    "error_class": "BedrockServiceError",
                },
                fields={
                    "model_id": self._model_id,
                    "retry_count": retry_count,
                    "error_code": "ThrottlingException",
                },
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.retry_count",
                retry_count,
                unit="Count",
                dimensions={"stage": stage_name, "status": "error"},
                fields={"model_id": self._model_id},
                config=self._obs_config,
            )
            raise BedrockServiceError(
                f"Bedrock throttled after {_MAX_RETRIES} retries"
            ) from last_exc

        try:
            stop_reason = response["stopReason"]
            message = response["output"]["message"]
        except KeyError as exc:
            duration_ms = stage_timer_elapsed_ms(call_start)
            emit_event(
                "orchestrator.bedrock.converse.completed",
                fields={
                    "stage": stage_name,
                    "status": "error",
                    "duration_ms": round(duration_ms, 3),
                    "model_id": self._model_id,
                    "retry_count": retry_count,
                    "error_class": "BedrockServiceError",
                    "error_code": "MalformedResponse",
                },
                level="error",
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={
                    "stage": stage_name,
                    "status": "error",
                    "error_class": "BedrockServiceError",
                },
                fields={
                    "model_id": self._model_id,
                    "retry_count": retry_count,
                    "error_code": "MalformedResponse",
                },
                config=self._obs_config,
            )
            raise BedrockServiceError(f"Unexpected Bedrock response format: {exc}") from exc

        usage_present = "usage" in response
        usage = response.get("usage") or {}
        input_tokens = int(usage.get("inputTokens") or usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("outputTokens") or usage.get("output_tokens") or 0)
        emit_metric(
            "orchestrator.bedrock.tokens_total",
            input_tokens,
            unit="Count",
            dimensions={"stage": stage_name, "direction": "input"},
            fields={"model_id": self._model_id, "usage_present": usage_present},
            config=self._obs_config,
        )
        emit_metric(
            "orchestrator.bedrock.tokens_total",
            output_tokens,
            unit="Count",
            dimensions={"stage": stage_name, "direction": "output"},
            fields={"model_id": self._model_id, "usage_present": usage_present},
            config=self._obs_config,
        )

        duration_ms = stage_timer_elapsed_ms(call_start)

        if stop_reason == "end_turn":
            text_parts = [
                block["text"]
                for block in message.get("content", [])
                if "text" in block
            ]
            text = "\n".join(text_parts)
            emit_event(
                "orchestrator.bedrock.converse.completed",
                fields={
                    "stage": stage_name,
                    "status": "success",
                    "duration_ms": round(duration_ms, 3),
                    "model_id": self._model_id,
                    "stop_reason": stop_reason,
                    "retry_count": retry_count,
                },
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={"stage": stage_name, "status": "success"},
                fields={
                    "model_id": self._model_id,
                    "stop_reason": stop_reason,
                    "retry_count": retry_count,
                },
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.retry_count",
                retry_count,
                unit="Count",
                dimensions={"stage": stage_name, "status": "success"},
                fields={"model_id": self._model_id, "stop_reason": stop_reason},
                config=self._obs_config,
            )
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
                emit_event(
                    "orchestrator.bedrock.converse.completed",
                    fields={
                        "stage": stage_name,
                        "status": "error",
                        "duration_ms": round(duration_ms, 3),
                        "model_id": self._model_id,
                        "stop_reason": stop_reason,
                        "retry_count": retry_count,
                        "error_class": "BedrockServiceError",
                        "error_code": "MissingToolUseBlocks",
                    },
                    level="error",
                    config=self._obs_config,
                )
                emit_metric(
                    "orchestrator.bedrock.duration_ms",
                    duration_ms,
                    unit="Milliseconds",
                    dimensions={
                        "stage": stage_name,
                        "status": "error",
                        "error_class": "BedrockServiceError",
                    },
                    fields={
                        "model_id": self._model_id,
                        "stop_reason": stop_reason,
                        "retry_count": retry_count,
                        "error_code": "MissingToolUseBlocks",
                    },
                    config=self._obs_config,
                )
                raise BedrockServiceError("Bedrock returned tool_use with no toolUse blocks")
            emit_event(
                "orchestrator.bedrock.converse.completed",
                fields={
                    "stage": stage_name,
                    "status": "success",
                    "duration_ms": round(duration_ms, 3),
                    "model_id": self._model_id,
                    "stop_reason": stop_reason,
                    "retry_count": retry_count,
                },
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={"stage": stage_name, "status": "success"},
                fields={
                    "model_id": self._model_id,
                    "stop_reason": stop_reason,
                    "retry_count": retry_count,
                },
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.retry_count",
                retry_count,
                unit="Count",
                dimensions={"stage": stage_name, "status": "success"},
                fields={"model_id": self._model_id, "stop_reason": stop_reason},
                config=self._obs_config,
            )
            return ConverseResult(
                stop_reason="tool_use",
                tool_requests=tool_requests,
                raw_message=message,
            )

        emit_event(
            "orchestrator.bedrock.converse.completed",
            fields={
                "stage": stage_name,
                "status": "error",
                "duration_ms": round(duration_ms, 3),
                "model_id": self._model_id,
                "stop_reason": stop_reason,
                "retry_count": retry_count,
                "error_class": "BedrockServiceError",
                "error_code": "UnexpectedStopReason",
            },
            level="error",
            config=self._obs_config,
        )
        emit_metric(
            "orchestrator.bedrock.duration_ms",
            duration_ms,
            unit="Milliseconds",
            dimensions={
                "stage": stage_name,
                "status": "error",
                "error_class": "BedrockServiceError",
            },
            fields={
                "model_id": self._model_id,
                "stop_reason": stop_reason,
                "retry_count": retry_count,
                "error_code": "UnexpectedStopReason",
            },
            config=self._obs_config,
        )
        raise BedrockServiceError(f"Unexpected stop_reason: {stop_reason!r}")
