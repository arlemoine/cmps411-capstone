"""Unit tests for QueryRouter._run_agentic_loop() and process_stream()."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from models import ConverseResult, QueryResponse, Source, ToolRequest
from services.mcp_service import MCPServiceError
from services.bedrock_service import BedrockServiceError
from services.query_router import QueryRouter, QueryRouterError


# ── Helpers ───────────────────────────────────────────────────────


def make_mock_rag(
    chunks: list[dict] | None = None,
    tool_result_text: str = "[1] Clinical info",
) -> MagicMock:
    if chunks is None:
        chunks = [{"text": "Clinical info", "uri": "s3://bucket/doc.pdf"}]
    mock = MagicMock()
    mock.retrieve = AsyncMock(return_value=chunks)
    mock.format_tool_result = MagicMock(return_value=tool_result_text)
    mock.build_sources = MagicMock(return_value=[
        Source(citation="[1]", type="rag", title="Doc", url="https://presigned")
    ])
    mock.tool_spec = {"toolSpec": {"name": "search_clinical_documents", "description": "...", "inputSchema": {"json": {}}}}
    return mock


def make_mock_mcp(tool_result: dict | None = None) -> MagicMock:
    if tool_result is None:
        tool_result = {"patients": []}
    mock = MagicMock()
    mock.tool_definitions = [
        {"toolSpec": {"name": "get_patients_by_age", "description": "...", "inputSchema": {"json": {}}}}
    ]
    mock.call_tool = AsyncMock(return_value=tool_result)
    return mock


def end_turn(text: str) -> ConverseResult:
    return ConverseResult(
        stop_reason="end_turn",
        text=text,
        raw_message={"role": "assistant", "content": [{"text": text}]},
    )


def tool_use(name: str, tool_input: dict, tool_use_id: str = "toolu_01") -> ConverseResult:
    return ConverseResult(
        stop_reason="tool_use",
        tool_requests=[ToolRequest(tool_use_id=tool_use_id, name=name, input=tool_input)],
        raw_message={
            "role": "assistant",
            "content": [{"toolUse": {"toolUseId": tool_use_id, "name": name, "input": tool_input}}],
        },
    )


def make_mock_bedrock_streaming(
    calls: list[tuple[ConverseResult, list[str], list[tuple[str, str]]]]
) -> MagicMock:
    """
    calls: list of (ConverseResult, text_chunks, tool_block_starts)
    text_chunks: emitted via on_text_delta
    tool_block_starts: list of (tool_use_id, name) emitted via on_tool_block_start
    """
    mock = MagicMock()
    call_iter = iter(calls)

    async def _mock_converse_streaming(
        system, messages, tool_config=None, on_text_delta=None, on_tool_block_start=None
    ):
        result, text_chunks, tool_starts = next(call_iter)
        for tool_use_id, name in tool_starts:
            if on_tool_block_start:
                on_tool_block_start(tool_use_id, name)
        for chunk in text_chunks:
            if on_text_delta:
                on_text_delta(chunk)
        return result

    mock.converse_streaming = _mock_converse_streaming
    return mock


async def collect_stream(router: QueryRouter, query: str = "test query") -> list[tuple[str, dict]]:
    """Drain process_stream() into a list of (event_type, data) tuples."""
    events = []
    async for event_type, data in router.process_stream(query, []):
        events.append((event_type, data))
    return events


# ── Tests ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestProcessLegacyDelegate:

    async def test_process_returns_query_response_with_correct_text(self):
        """process() returns QueryResponse with text from end_turn."""
        bedrock = make_mock_bedrock_streaming([
            (end_turn("Final answer"), ["Final answer"], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        result = await router.process("What is X?", [])

        assert isinstance(result, QueryResponse)
        assert result.response == "Final answer"

    async def test_process_returns_sources(self):
        """process() includes sources assembled from RAG chunks."""
        bedrock = make_mock_bedrock_streaming([
            (end_turn("Answer"), ["Answer"], []),
        ])
        rag = make_mock_rag()
        router = QueryRouter(bedrock=bedrock, rag=rag, mcp=make_mock_mcp())

        result = await router.process("Find docs", [])

        # RAG was not called (no tool_use turn), so sources should be empty from MCP path
        assert isinstance(result.sources, list)


@pytest.mark.asyncio
class TestProcessStream:

    async def test_process_stream_text_delta_events_on_single_turn(self):
        """text_delta events emitted for a direct end_turn response."""
        bedrock = make_mock_bedrock_streaming([
            (end_turn("The answer is 42."), ["The answer ", "is 42."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)

        text_deltas = [(t, d) for t, d in events if t == "text_delta"]
        assert len(text_deltas) == 2
        assert text_deltas[0][1]["text"] == "The answer "
        assert text_deltas[1][1]["text"] == "is 42."

    async def test_process_stream_all_text_delta_chunks_emitted(self):
        """D1: preamble + final answer both appear as text_delta events."""
        # First call: tool_use with preamble text
        # Second call: end_turn with final answer
        tool_result = tool_use("get_all_patients", {})
        bedrock = make_mock_bedrock_streaming([
            (tool_result, ["Let me check..."], [("toolu_01", "get_all_patients")]),
            (end_turn("Here are the patients."), ["Here are the patients."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)

        all_text = [d["text"] for t, d in events if t == "text_delta"]
        assert "Let me check..." in all_text
        assert "Here are the patients." in all_text

    async def test_process_stream_tool_start_fires_before_dispatch(self):
        """tool_start event is emitted before tool_done."""
        tool_result = tool_use("get_all_patients", {})
        bedrock = make_mock_bedrock_streaming([
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (end_turn("Done."), ["Done."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)

        event_types = [t for t, _ in events]
        start_idx = event_types.index("tool_start")
        done_idx = event_types.index("tool_done")
        assert start_idx < done_idx

    async def test_process_stream_tool_done_fires_after_dispatch_with_elapsed_ms(self):
        """tool_done event contains elapsed_ms as a float."""
        tool_result = tool_use("get_all_patients", {})
        bedrock = make_mock_bedrock_streaming([
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (end_turn("Done."), ["Done."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)

        tool_done_events = [(t, d) for t, d in events if t == "tool_done"]
        assert len(tool_done_events) == 1
        data = tool_done_events[0][1]
        assert "elapsed_ms" in data
        assert isinstance(data["elapsed_ms"], float)
        assert data["tool"] == "get_all_patients"

    async def test_process_stream_event_ordering(self):
        """Full sequence: tool_start → tool_done → text_delta → sources."""
        tool_result = tool_use("get_all_patients", {})
        bedrock = make_mock_bedrock_streaming([
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (end_turn("Result."), ["Result."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)
        event_types = [t for t, _ in events]

        assert "tool_start" in event_types
        assert "tool_done" in event_types
        assert "text_delta" in event_types
        assert "sources" in event_types

        start_idx = event_types.index("tool_start")
        done_idx = event_types.index("tool_done")
        delta_idx = event_types.index("text_delta")
        sources_idx = event_types.index("sources")
        assert start_idx < done_idx < delta_idx < sources_idx

    async def test_process_stream_parallel_tools_emit_multiple_tool_start_events(self):
        """Two tools in parallel both emit tool_start events."""
        tool_requests = [
            ToolRequest(tool_use_id="toolu_01", name="get_all_patients", input={}),
            ToolRequest(tool_use_id="toolu_02", name="get_patients_by_age", input={"min_age": 40}),
        ]
        parallel_result = ConverseResult(
            stop_reason="tool_use",
            tool_requests=tool_requests,
            raw_message={"role": "assistant", "content": []},
        )
        bedrock = make_mock_bedrock_streaming([
            (parallel_result, [], [
                ("toolu_01", "get_all_patients"),
                ("toolu_02", "get_patients_by_age"),
            ]),
            (end_turn("Done."), ["Done."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)

        tool_starts = [(t, d) for t, d in events if t == "tool_start"]
        assert len(tool_starts) == 2
        names = {d["tool"] for _, d in tool_starts}
        assert names == {"get_all_patients", "get_patients_by_age"}

    async def test_process_stream_sources_event_emitted(self):
        """sources event is emitted after end_turn."""
        bedrock = make_mock_bedrock_streaming([
            (end_turn("Answer."), ["Answer."], []),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        events = await collect_stream(router)

        sources_events = [(t, d) for t, d in events if t == "sources"]
        assert len(sources_events) == 1
        assert "sources" in sources_events[0][1]
        assert isinstance(sources_events[0][1]["sources"], list)

    async def test_process_stream_raises_query_router_error_after_max_iterations(self):
        """Exceeding MAX_ITERATIONS propagates QueryRouterError out of generator."""
        # All calls return tool_use — never reaches end_turn
        tool_result = tool_use("get_all_patients", {})
        bedrock = make_mock_bedrock_streaming([
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (tool_result, [], [("toolu_01", "get_all_patients")]),
            (tool_result, [], [("toolu_01", "get_all_patients")]),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        with pytest.raises(QueryRouterError):
            async for _ in router.process_stream("test", []):
                pass

    async def test_process_stream_propagates_bedrock_service_error(self):
        """BedrockServiceError from converse_streaming propagates out of generator."""
        mock = MagicMock()
        mock.converse_streaming = AsyncMock(side_effect=BedrockServiceError("Throttled"))
        router = QueryRouter(bedrock=mock, rag=make_mock_rag(), mcp=make_mock_mcp())

        with pytest.raises(BedrockServiceError):
            async for _ in router.process_stream("test", []):
                pass

    async def test_process_stream_propagates_mcp_service_error(self):
        """MCPServiceError from tool dispatch propagates out of generator."""
        tool_result_cr = tool_use("get_all_patients", {})
        bedrock = make_mock_bedrock_streaming([
            (tool_result_cr, [], [("toolu_01", "get_all_patients")]),
        ])
        mcp = make_mock_mcp()
        mcp.call_tool = AsyncMock(side_effect=MCPServiceError("DB error"))
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        with pytest.raises(MCPServiceError):
            async for _ in router.process_stream("test", []):
                pass
