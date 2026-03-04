"""Query router — agentic orchestration loop using Bedrock tool_use.

Replaces the Phase 1 RAG-only query path. Claude decides which tools to call
(search_clinical_documents via RAG, or any of the MCP database tools), and
this router dispatches them, feeds results back, and loops until Claude
produces a final response.
"""

import asyncio
import logging

from models import ConverseResult, QueryResponse, Source, ToolRequest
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

    def __init__(
        self,
        bedrock: BedrockService,
        rag: RAGService,
        mcp: MCPService,
    ) -> None:
        self._bedrock = bedrock
        self._rag = rag
        self._mcp = mcp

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

        for iteration in range(self.MAX_ITERATIONS):
            result: ConverseResult = await self._bedrock.converse(
                _SYSTEM_PROMPT, messages, tool_config
            )

            if result.stop_reason == "end_turn":
                sources = self._assemble_sources(rag_chunks_by_call, mcp_calls)
                return QueryResponse(
                    conversation_id="",
                    response=result.text,
                    sources=sources,
                )

            # Append Claude's full raw_message to preserve conversation context
            messages.append(result.raw_message)

            tool_names = [tr.name for tr in result.tool_requests]
            logger.warning(
                "Iteration %d/%d: Claude requested %d tool(s) %s, no final response yet",
                iteration + 1,
                self.MAX_ITERATIONS,
                len(result.tool_requests),
                tool_names,
            )

            # Dispatch all tool calls in parallel; asyncio.gather preserves input order.
            # return_exceptions=True prevents one failure from cancelling sibling tasks.
            dispatch_results = await asyncio.gather(
                *[self._dispatch(tr) for tr in result.tool_requests],
                return_exceptions=True,
            )

            # If any dispatch raised, log and re-raise the first exception
            for r in dispatch_results:
                if isinstance(r, Exception):
                    logger.error("Tool dispatch failed during gather: %s", r)
                    raise r

            # Collect source data from dispatch_results in guaranteed order
            for r in dispatch_results:
                if "rag_chunks" in r:
                    rag_chunks_by_call.append(r["rag_chunks"])
                if "mcp_call" in r:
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

        raise QueryRouterError(
            f"Agentic loop did not produce a final response after {self.MAX_ITERATIONS} iterations. "
            f"Tools called: {len(mcp_calls)} MCP, {len(rag_chunks_by_call)} RAG. "
            f"Last stop_reason: {result.stop_reason}"
        )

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
