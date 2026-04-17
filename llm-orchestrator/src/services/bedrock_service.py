"""Bedrock LLM service — invokes Claude via the AWS Bedrock Converse API."""

import asyncio
import json
import logging
import random
from collections.abc import AsyncGenerator, Callable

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

    # LEGACY: Not intended for active use. Retained for backward compatibility
    # with POST /api/query (non-streaming). Use converse_streaming() for all
    # new integrations.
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

    async def _iter_stream_events(self, **kwargs) -> AsyncGenerator[dict, None]:
        """Yield raw Bedrock converse_stream event dicts.

        Applies ThrottlingException retry (same logic as converse()).
        Non-throttle ClientErrors raise immediately as BedrockServiceError.
        Mid-stream errors raise BedrockServiceError.
        """
        queue: asyncio.Queue[dict | None | Exception] = asyncio.Queue()
        loop = asyncio.get_running_loop()
        last_exc: ClientError | None = None
        retry_count = 0

        for attempt in range(_MAX_RETRIES):
            try:
                response = await asyncio.to_thread(self._client.converse_stream, **kwargs)
                break
            except ClientError as exc:
                error_code = exc.response["Error"]["Code"]
                if error_code != "ThrottlingException":
                    raise BedrockServiceError(f"Bedrock API error: {exc}") from exc
                last_exc = exc
                if attempt < _MAX_RETRIES - 1:
                    retry_count += 1
                    max_delay = _RETRY_BASE_DELAY * (2 ** attempt)
                    delay = random.uniform(0, max_delay)
                    emit_event(
                        "orchestrator.bedrock.converse.retry",
                        fields={
                            "stage": "bedrock.converse_streaming",
                            "retry_attempt": retry_count,
                            "retry_delay_ms": round(delay * 1000.0, 3),
                            "error_code": error_code,
                        },
                        level="warning",
                        config=self._obs_config,
                    )
                    await asyncio.sleep(delay)
        else:
            raise BedrockServiceError(
                f"Bedrock throttled after {_MAX_RETRIES} retries"
            ) from last_exc

        def _drain() -> None:
            try:
                for event in response["stream"]:
                    loop.call_soon_threadsafe(queue.put_nowait, event)
                loop.call_soon_threadsafe(queue.put_nowait, None)  # sentinel
            except Exception as exc:
                loop.call_soon_threadsafe(queue.put_nowait, exc)

        executor_future = loop.run_in_executor(None, _drain)

        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if isinstance(item, Exception):
                    raise BedrockServiceError(f"Bedrock stream error: {item}") from item
                yield item
        finally:
            # If Bedrock errors mid-stream while the drain thread is stalled on a network
            # read, this await can block the event loop for up to read_timeout (60 s).
            # This is a known, bounded consequence of the boto3 threading bridge.
            try:
                await asyncio.wrap_future(executor_future)
            except Exception as exc:
                raise BedrockServiceError(f"Bedrock stream drain error: {exc}") from exc

    async def converse_streaming(
        self,
        system_prompt: str,
        messages: list[dict],
        tool_config: dict | None = None,
        on_text_delta: Callable[[str], None] | None = None,
        on_tool_block_start: Callable[[str, str], None] | None = None,
    ) -> ConverseResult:
        """Stream a Bedrock call, invoking callbacks as events arrive.

        on_text_delta(chunk): called for each text token on any turn,
            including preamble text before tool calls.
        on_tool_block_start(tool_use_id, name): called at contentBlockStart
            for toolUse blocks — fires before tool input is fully assembled.

        State is tracked per contentBlockIndex (D2).

        Returns ConverseResult identical in structure to converse().
        Raises BedrockServiceError on malformed tool input JSON (D3).
        """
        stage_name = "bedrock.converse_streaming"
        call_start = stage_timer_start()

        bedrock_messages = []
        for msg in messages:
            content = msg["content"]
            if isinstance(content, str):
                bedrock_messages.append({"role": msg["role"], "content": [{"text": content}]})
            else:
                bedrock_messages.append({"role": msg["role"], "content": content})

        kwargs: dict = {
            "modelId": self._model_id,
            "system": [{"text": system_prompt}],
            "messages": bedrock_messages,
        }
        if tool_config is not None:
            kwargs["toolConfig"] = tool_config

        # Index-keyed block state (D2)
        # Each entry: {"type": "text"|"toolUse", "parts": [...],
        #              "tool_use_id": str|None, "name": str|None}
        blocks: dict[int, dict] = {}
        stop_reason: str | None = None

        async for event in self._iter_stream_events(**kwargs):

            if "contentBlockStart" in event:
                cbs = event["contentBlockStart"]
                idx = cbs["contentBlockIndex"]
                start = cbs.get("start", {})
                if "toolUse" in start:
                    blocks[idx] = {
                        "type": "toolUse",
                        "parts": [],
                        "tool_use_id": start["toolUse"]["toolUseId"],
                        "name": start["toolUse"]["name"],
                    }
                    if on_tool_block_start:
                        on_tool_block_start(start["toolUse"]["toolUseId"], start["toolUse"]["name"])
                else:
                    blocks[idx] = {"type": "text", "parts": [], "tool_use_id": None, "name": None}

            elif "contentBlockDelta" in event:
                cbd = event["contentBlockDelta"]
                idx = cbd["contentBlockIndex"]
                delta = cbd["delta"]
                block = blocks.get(idx)
                if block is None:
                    if "text" in delta:
                        # Bedrock omits contentBlockStart for the first text block.
                        blocks[idx] = {"type": "text", "parts": [], "tool_use_id": None, "name": None}
                        block = blocks[idx]
                    else:
                        continue  # unknown non-text block — skip
                if block["type"] == "text" and "text" in delta:
                    chunk = delta["text"]
                    block["parts"].append(chunk)
                    if on_text_delta:
                        on_text_delta(chunk)
                elif block["type"] == "toolUse" and "toolUse" in delta:
                    block["parts"].append(delta["toolUse"].get("input", ""))

            elif "contentBlockStop" in event:
                # Block is complete; finalization handled after messageStop
                pass

            elif "messageStop" in event:
                stop_reason = event["messageStop"]["stopReason"]

            elif "metadata" in event:
                usage = event["metadata"].get("usage", {})
                input_tokens = int(usage.get("inputTokens") or 0)
                output_tokens = int(usage.get("outputTokens") or 0)
                for direction, count in (("input", input_tokens), ("output", output_tokens)):
                    emit_metric(
                        "orchestrator.bedrock.tokens_total",
                        count,
                        unit="Count",
                        dimensions={"stage": stage_name, "direction": direction},
                        fields={"model_id": self._model_id},
                        config=self._obs_config,
                    )

        # Reconstruct content list in index order for raw_message threading
        content_blocks: list[dict] = []
        for idx in sorted(blocks.keys()):
            block = blocks[idx]
            if block["type"] == "text":
                content_blocks.append({"text": "".join(block["parts"])})
            elif block["type"] == "toolUse":
                raw_input = "".join(block["parts"])
                try:
                    input_dict = json.loads(raw_input) if raw_input else {}
                except json.JSONDecodeError as exc:
                    # D3: fail loudly — no fallback to {}
                    raise BedrockServiceError(
                        f"Malformed tool input JSON from Bedrock for tool {block['name']!r}"
                    ) from exc
                content_blocks.append({"toolUse": {
                    "toolUseId": block["tool_use_id"],
                    "name": block["name"],
                    "input": input_dict,
                }})

        raw_message = {"role": "assistant", "content": content_blocks}
        duration_ms = stage_timer_elapsed_ms(call_start)

        if stop_reason is None:
            raise BedrockServiceError("Bedrock stream ended without a messageStop event")

        if stop_reason == "end_turn":
            emit_event(
                "orchestrator.bedrock.converse.completed",
                fields={
                    "stage": stage_name,
                    "status": "success",
                    "duration_ms": round(duration_ms, 3),
                    "model_id": self._model_id,
                    "stop_reason": stop_reason,
                },
                config=self._obs_config,
            )
            emit_metric(
                "orchestrator.bedrock.duration_ms",
                duration_ms,
                unit="Milliseconds",
                dimensions={"stage": stage_name, "status": "success"},
                fields={"model_id": self._model_id, "stop_reason": stop_reason},
                config=self._obs_config,
            )
            text_parts = [b["text"] for b in content_blocks if "text" in b]
            text = "\n".join(text_parts)
            return ConverseResult(stop_reason="end_turn", text=text, raw_message=raw_message)

        if stop_reason == "tool_use":
            tool_requests = [
                ToolRequest(
                    tool_use_id=b["toolUse"]["toolUseId"],
                    name=b["toolUse"]["name"],
                    input=b["toolUse"]["input"],
                )
                for b in content_blocks if "toolUse" in b
            ]
            if not tool_requests:
                raise BedrockServiceError("Bedrock returned tool_use with no toolUse blocks")
            return ConverseResult(
                stop_reason="tool_use",
                tool_requests=tool_requests,
                raw_message=raw_message,
            )

        raise BedrockServiceError(f"Unexpected stop_reason: {stop_reason!r}")
