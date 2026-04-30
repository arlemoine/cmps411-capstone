"""Query router — agentic orchestration loop using Bedrock tool_use.

Replaces the Phase 1 RAG-only query path. Claude decides which tools to call
(search_clinical_documents via RAG, or any of the MCP database tools), and
this router dispatches them, feeds results back, and loops until Claude
produces a final response.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Callable

from models import ConverseResult, QueryResponse, Source, ToolRequest
from observability import (
    ObservabilityConfig,
    emit_event,
    emit_metric,
    stage_timer_elapsed_ms,
    stage_timer_start,
)
from services.bedrock_service import BedrockService
from services.mcp_service import MCPService
from services.rag_service import RAGService

logger = logging.getLogger("orchestrator.router")


# ── Constants ─────────────────────────────────────────────────────────────────


_SYSTEM_PROMPT = (
    "You are a helpful healthcare information assistant for healthcare providers. "
    "You have access to tools for searching clinical documentation "
    "and querying structured patient data in the system.\n\n"
    "Guidelines:\n"
    "- Use search_clinical_documents when the user asks about medical conditions, "
    "clinical guidelines, treatment protocols, or general healthcare topics.\n"
    "- Use the database tools (get_patient_full_info, get_patients_by_age, etc.) "
    "when the user asks about specific patient records, VA eligibility, "
    "service-connected disabilities, military service history, or exposure records.\n"
    "- For multi-part questions that require both context and data, call both tool types.\n"
    "- patient_id values are UUIDs — use a patient search tool first if you only have a name.\n"
    "- When citing document sources, use the [N] reference markers from search results.\n"
    "- Only report what tools return. Do not speculate about patient data.\n\n"
    "Response format:\n"
    "- Match response length to query complexity. Simple factual lookups get only a few sentences. "
    "Complex multi-part questions may need several paragraphs.\n"
    "- For patient data queries, lead with the requested data. "
    "Add context only if clinically relevant.\n"
    "- Do not pad responses with generic health disclaimers or "
    "information the user did not ask for.\n"
    "- When presenting structured data (medications, lab results, etc.), use concise "
    "formatting — tables or short bullet points, not full prose for each item."
    "- Use fewer emojis in responses."
)

# ── Exceptions ────────────────────────────────────────────────────────────────


class QueryRouterError(Exception):
    """Raised when the agentic routing loop fails (max iterations, unexpected state)."""


# ── QueryRouter ───────────────────────────────────────────────────────────────


class QueryRouter:
    """Orchestrates an agentic tool_use loop between Bedrock, RAG, and MCP.

    Builds a unified tool config from RAG and MCP tool specs, calls Claude via
    the Bedrock Converse API, dispatches any requested tools in parallel, feeds
    results back, and loops until Claude produces a final response or
    MAX_ITERATIONS is reached.
    """

    MAX_ITERATIONS = 5
    SLOW_DISPATCH_THRESHOLD_MS = 2000.0

    def __init__(
        self,
        bedrock: BedrockService,
        rag: RAGService,
        mcp: MCPService,
        obs_config: ObservabilityConfig | None = None,
    ) -> None:
        self._bedrock = bedrock
        self._rag = rag
        self._mcp = mcp
        self._obs_config = obs_config

    def _emit_router_summary(
        self,
        *,
        status: str,
        router_start: float,
        iteration_count: int,
        tool_dispatch_count_total: int,
        rag_call_count: int,
        mcp_call_count: int,
        stop_reason: str | None,
        error_class: str | None = None,
        error_stage: str | None = None,
    ) -> None:
        duration_ms = stage_timer_elapsed_ms(router_start)
        event_fields = {
            "stage": "query_router.process",
            "status": status,
            "duration_ms": round(duration_ms, 3),
            "iteration_count": iteration_count,
            "tool_dispatch_count_total": tool_dispatch_count_total,
            "rag_call_count": rag_call_count,
            "mcp_call_count": mcp_call_count,
        }

        if stop_reason:
            event_fields["stop_reason"] = stop_reason
        if error_class:
            event_fields["error_class"] = error_class
        if error_stage:
            event_fields["error_stage"] = error_stage

        emit_event(
            "orchestrator.query.router.completed",
            fields=event_fields,
            level="error" if status == "error" else "info",
            config=self._obs_config,
        )

        metric_dimensions = {
            "stage": "query_router.process",
            "status": status,
        }
        if error_class:
            metric_dimensions["error_class"] = error_class

        metric_fields = {
            "iteration_count": iteration_count,
            "tool_dispatch_count_total": tool_dispatch_count_total,
            "rag_call_count": rag_call_count,
            "mcp_call_count": mcp_call_count,
        }
        if stop_reason:
            metric_fields["stop_reason"] = stop_reason
        if error_stage:
            metric_fields["error_stage"] = error_stage

        emit_metric(
            "orchestrator.query.router.duration_ms",
            duration_ms,
            unit="Milliseconds",
            dimensions=metric_dimensions,
            fields=metric_fields,
            config=self._obs_config,
        )

    # LEGACY: Not intended for active use. Retained for backward compatibility
    # with POST /api/query (non-streaming endpoint). Use process_stream() for
    # all new integrations.
    async def process(self, query: str, history: list[dict], user_id: str | None = None) -> QueryResponse:
        """Route a query through the agentic tool_use loop (legacy blocking path).

        Delegates to _run_agentic_loop() with no event callback.
        """
        text, sources = await self._run_agentic_loop(query, history, on_event=None, user_id=user_id)
        return QueryResponse(conversation_id="", response=text, sources=sources)

    async def _run_agentic_loop(
        self,
        query: str,
        history: list[dict],
        on_event: Callable[[str, dict], None] | None = None,
        user_id: str | None = None,
    ) -> tuple[str, list[Source]]:
        """Canonical agentic tool_use loop.

        on_event(event_type, data): sync callback for all events
            (tool_start, tool_done, text_delta, sources).
            If None, events are silently dropped (legacy path).

        text_delta carries all streamed text including preamble (D1).
        event_generator() in main.py accumulates text_delta chunks for persistence.

        Returns (final_text, sources).
        """
        messages: list[dict] = list(history) + [{"role": "user", "content": [{"text": query}]}]
        tool_config = {"tools": [self._rag.tool_spec] + self._mcp.tool_definitions}

        rag_chunks_by_call: list[list[dict]] = []
        mcp_calls: list[tuple[str, dict, dict]] = []
        router_start = stage_timer_start()
        iteration_count = 0
        tool_dispatch_count_total = 0
        rag_call_count = 0
        mcp_call_count = 0
        last_stop_reason: str | None = None
        current_stage = "query_router.process"

        try:
            for iteration in range(self.MAX_ITERATIONS):
                iteration_count = iteration + 1
                current_stage = "query_router.bedrock_converse"

                def _on_text_delta(chunk: str, _iter: int = iteration_count) -> None:
                    if on_event:
                        on_event("text_delta", {"text": chunk})

                def _on_tool_block_start(
                    tool_use_id: str, name: str, _iter: int = iteration_count
                ) -> None:
                    if on_event:
                        on_event("tool_start", {
                            "tool": name,
                            "tool_use_id": tool_use_id,
                            "iteration": _iter,
                        })

                result: ConverseResult = await self._bedrock.converse_streaming(
                    _SYSTEM_PROMPT, messages, tool_config,
                    on_text_delta=_on_text_delta,
                    on_tool_block_start=_on_tool_block_start,
                )
                last_stop_reason = result.stop_reason

                if result.stop_reason == "end_turn":
                    current_stage = "query_router.source_assembly"
                    sources = self._assemble_sources(rag_chunks_by_call, mcp_calls)
                    self._emit_router_summary(
                        status="success",
                        router_start=router_start,
                        iteration_count=iteration_count,
                        tool_dispatch_count_total=tool_dispatch_count_total,
                        rag_call_count=rag_call_count,
                        mcp_call_count=mcp_call_count,
                        stop_reason=last_stop_reason,
                    )
                    if on_event:
                        on_event("sources", {"sources": [s.model_dump() for s in sources]})
                    return result.text, sources

                # Append Claude's full raw_message to preserve conversation context
                messages.append(result.raw_message)

                tool_names = [tr.name for tr in result.tool_requests]
                tool_dispatch_count_total += len(result.tool_requests)
                logger.info(
                    "Iteration %d/%d: Claude requested %d tool(s) %s, continuing loop",
                    iteration + 1,
                    self.MAX_ITERATIONS,
                    len(result.tool_requests),
                    tool_names,
                )

                current_stage = "query_router.dispatch"
                dispatch_start = stage_timer_start()

                async def _timed_dispatch(tr: ToolRequest, uid: str | None = None) -> tuple[dict, float]:
                    t = stage_timer_start()
                    r = await self._dispatch(tr)
                    return r, stage_timer_elapsed_ms(t)

                dispatch_results_timed = await asyncio.gather(
                    *[_timed_dispatch(tr, user_id) for tr in result.tool_requests],
                    return_exceptions=True,
                )
                dispatch_duration_ms = stage_timer_elapsed_ms(dispatch_start)

                # If any dispatch raised, emit detail and re-raise the first exception
                for item in dispatch_results_timed:
                    if isinstance(item, Exception):
                        emit_event(
                            "orchestrator.query.router.iteration.dispatch.error",
                            fields={
                                "stage": "query_router.dispatch",
                                "status": "error",
                                "iteration": iteration + 1,
                                "dispatch_duration_ms": round(dispatch_duration_ms, 3),
                                "tool_count": len(result.tool_requests),
                                "tool_names": tool_names,
                                "error_class": type(item).__name__,
                            },
                            level="error",
                            config=self._obs_config,
                        )
                        logger.error("Tool dispatch failed during gather: %s", item)
                        raise item

                if dispatch_duration_ms >= self.SLOW_DISPATCH_THRESHOLD_MS:
                    emit_event(
                        "orchestrator.query.router.iteration.dispatch.slow",
                        fields={
                            "stage": "query_router.dispatch",
                            "status": "slow",
                            "iteration": iteration + 1,
                            "dispatch_duration_ms": round(dispatch_duration_ms, 3),
                            "tool_count": len(result.tool_requests),
                            "tool_names": tool_names,
                        },
                        level="warning",
                        config=self._obs_config,
                    )

                # Emit tool_done per tool and collect source data
                for tr, (r, elapsed) in zip(result.tool_requests, dispatch_results_timed):
                    if on_event:
                        on_event("tool_done", {
                            "tool": tr.name,
                            "tool_use_id": tr.tool_use_id,
                            "elapsed_ms": round(elapsed, 1),
                            "iteration": iteration_count,
                        })
                    if "rag_chunks" in r:
                        rag_call_count += 1
                        rag_chunks_by_call.append(r["rag_chunks"])
                    if "mcp_call" in r:
                        mcp_call_count += 1
                        mcp_calls.append(r["mcp_call"])

                # All tool results go into a single user message (Bedrock requirement)
                tool_result_content = []
                for r, _ in dispatch_results_timed:
                    if "text" in r:
                        content_block = [{"text": r["text"]}]
                    else:
                        content_block = [{"json": r["json"]}]
                    tool_result_content.append({
                        "toolResult": {
                            "toolUseId": r["tool_use_id"],
                            "content": content_block,
                        }
                    })
                messages.append({"role": "user", "content": tool_result_content})

            current_stage = "query_router.max_iterations"
            raise QueryRouterError(
                f"Agentic loop did not produce a final response after {self.MAX_ITERATIONS} iterations. "
                f"Tools called: {len(mcp_calls)} MCP, {len(rag_chunks_by_call)} RAG. "
                f"Last stop_reason: {last_stop_reason}"
            )
        except Exception as exc:
            logger.error("Query router error at stage %s: %s: %s", current_stage, type(exc).__name__, exc)
            self._emit_router_summary(
                status="error",
                router_start=router_start,
                iteration_count=iteration_count,
                tool_dispatch_count_total=tool_dispatch_count_total,
                rag_call_count=rag_call_count,
                mcp_call_count=mcp_call_count,
                stop_reason=last_stop_reason,
                error_class=type(exc).__name__,
                error_stage=current_stage,
            )
            raise

    async def process_stream(
        self,
        query: str,
        history: list[dict],
        user_id: str | None = None,
    ) -> AsyncGenerator[tuple[str, dict], None]:
        """Streaming entry point. Yields (event_type, data_dict) tuples.

        Emits: tool_start, tool_done, text_delta, sources.
        Caller (main.py) emits 'done' after persistence.
        Exceptions propagate out of the generator.
        """
        queue: asyncio.Queue[tuple[str, dict] | None | Exception] = asyncio.Queue()

        def on_event(event_type: str, data: dict) -> None:
            queue.put_nowait((event_type, data))

        async def _run() -> None:
            try:
                await self._run_agentic_loop(query, history, on_event=on_event, user_id=user_id)
            except Exception as exc:
                queue.put_nowait(exc)
                return
            queue.put_nowait(None)  # sentinel: completed normally

        task = asyncio.create_task(_run())

        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                if isinstance(item, Exception):
                    await task
                    raise item
                yield item
        except GeneratorExit:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            raise

        await task  # surface any unexpected task exception

    async def _dispatch(self, tr: ToolRequest, user_id: str | None = None) -> dict:
        """Dispatch a single tool call and return a result dict.

        Returns a dict containing:
        - ``tool_use_id``: echoed from the ToolRequest (required for tool_result message)
        - ``text`` or ``json``: the tool result content for Bedrock
        - ``rag_chunks``: (RAG only) raw chunks for source assembly
        - ``mcp_call``: (MCP only) ``(tool_name, input, result)`` tuple for source assembly
        """
        if tr.name == "search_clinical_documents":
            query_text = tr.input.get("query")
            if not query_text:
                logger.warning(
                    "search_clinical_documents called without query (tool_use_id=%s)",
                    tr.tool_use_id,
                )
                emit_event(
                    "orchestrator.query.router.dispatch.invalid_tool_input",
                    fields={
                        "stage": "query_router.dispatch",
                        "status": "invalid_input",
                        "tool_name": tr.name,
                        "tool_use_id": tr.tool_use_id,
                        "error_class": "MissingQueryInput",
                    },
                    level="warning",
                    config=self._obs_config,
                )
                return {
                    "tool_use_id": tr.tool_use_id,
                    "text": "Error: 'query' parameter is required for search_clinical_documents",
                }
            chunks = await self._rag.retrieve(query_text)
            return {
                "tool_use_id": tr.tool_use_id,
                "text": self._rag.format_tool_result(chunks),
                "rag_chunks": chunks,
            }
        else:
            result = await self._mcp.call_tool(tr.name, tr.input, user_id=user_id)
            # Bedrock toolResult.json must be an object, not an array.
            json_payload = result if isinstance(result, dict) else {"results": result}
            return {
                "tool_use_id": tr.tool_use_id,
                "json": json_payload,
                "mcp_call": (tr.name, tr.input, result),
            }

    def _assemble_sources(
        self,
        rag_chunks_by_call: list[list[dict]],
        mcp_calls: list[tuple[str, dict, dict]],
    ) -> list[Source]:
        """Build a flat, sequentially numbered source list: RAG sources first, then MCP."""
        sources: list[Source] = []

        # RAG sources — build_sources() numbers them starting at [1] per call,
        # so we collect all and re-number across calls
        for chunks in rag_chunks_by_call:
            sources.extend(self._rag.build_sources(chunks))

        for i, source in enumerate(sources):
            source.citation = f"[{i + 1}]"

        # MCP sources appended after, continuing the numbering
        mcp_start = len(sources) + 1
        for i, (tool_name, tool_input, result) in enumerate(mcp_calls):
            record_count = len(result) if isinstance(result, list) else 1
            sources.append(
                Source(
                    citation=f"[{mcp_start + i}]",
                    type="mcp",
                    title=tool_name,
                    description=f"Tool: {tool_name}",
                    metadata={
                        "input": tool_input,
                        "output": result,
                        "record_count": record_count,
                    },
                )
            )

        return sources
