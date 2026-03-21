"""Query router — agentic orchestration loop using Bedrock tool_use.

Replaces the Phase 1 RAG-only query path. Claude decides which tools to call
(search_clinical_documents via RAG, or any of the MCP database tools), and
this router dispatches them, feeds results back, and loops until Claude
produces a final response.
"""

import asyncio
import logging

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

    async def process(self, query: str, history: list[dict]) -> QueryResponse:
        """Route a query through the agentic tool_use loop.

        Args:
            query: The user's current question.
            history: Prior conversation messages as [{role, content, ...}, ...].

        Returns:
            A QueryResponse with the generated response text and all sources
            (RAG citations first, then MCP sources appended with sequential numbers).

        Raises:
            QueryRouterError: If Claude never produces end_turn within MAX_ITERATIONS.
            BedrockServiceError: If the Bedrock API call fails.
            MCPServiceError: If an MCP tool call fails (propagated to caller for 502).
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
                result: ConverseResult = await self._bedrock.converse(
                    _SYSTEM_PROMPT, messages, tool_config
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
                    return QueryResponse(
                        conversation_id="",
                        response=result.text,
                        sources=sources,
                    )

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

                # Dispatch all tool calls in parallel; asyncio.gather preserves input order.
                # return_exceptions=True prevents one failure from cancelling sibling tasks.
                current_stage = "query_router.dispatch"
                dispatch_start = stage_timer_start()
                dispatch_results = await asyncio.gather(
                    *[self._dispatch(tr) for tr in result.tool_requests],
                    return_exceptions=True,
                )
                dispatch_duration_ms = stage_timer_elapsed_ms(dispatch_start)

                # If any dispatch raised, emit detail and re-raise the first exception
                for r in dispatch_results:
                    if isinstance(r, Exception):
                        emit_event(
                            "orchestrator.query.router.iteration.dispatch.error",
                            fields={
                                "stage": "query_router.dispatch",
                                "status": "error",
                                "iteration": iteration + 1,
                                "dispatch_duration_ms": round(dispatch_duration_ms, 3),
                                "tool_count": len(result.tool_requests),
                                "tool_names": tool_names,
                                "error_class": type(r).__name__,
                            },
                            level="error",
                            config=self._obs_config,
                        )
                        logger.error("Tool dispatch failed during gather: %s", r)
                        raise r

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

                # Collect source data from dispatch_results in guaranteed order
                for r in dispatch_results:
                    if "rag_chunks" in r:
                        rag_call_count += 1
                        rag_chunks_by_call.append(r["rag_chunks"])
                    if "mcp_call" in r:
                        mcp_call_count += 1
                        mcp_calls.append(r["mcp_call"])

                # All tool results go into a single user message (Bedrock requirement)
                tool_result_content = []
                for r in dispatch_results:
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

    async def _dispatch(self, tr: ToolRequest) -> dict:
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
            result = await self._mcp.call_tool(tr.name, tr.input)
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
                    metadata={"input": tool_input, "record_count": record_count},
                )
            )

        return sources
