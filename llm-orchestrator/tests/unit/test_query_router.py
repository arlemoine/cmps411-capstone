"""Unit tests for QueryRouter.

TDD cycle — tests are written before the implementation.
All three service dependencies (BedrockService, RAGService, MCPService) are mocked.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from models import ConverseResult, QueryResponse, Source, ToolRequest
import services.query_router as query_router_module
from services.mcp_service import MCPServiceError
from services.query_router import QueryRouter, QueryRouterError


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_mock_bedrock(results: list[ConverseResult]) -> MagicMock:
    """Return a mock BedrockService whose converse_streaming() returns results in sequence.

    Calls are recorded in mock.converse_streaming_calls as (system, messages, tool_config)
    tuples so tests can inspect the messages passed on each invocation.
    For backward compatibility with tests that used mock.converse.call_args_list,
    mock.converse is also a MagicMock whose call_args_list mirrors the streaming calls.
    """
    mock = MagicMock()
    result_iter = iter(results)

    async def _converse_streaming(
        system, messages, tool_config=None, on_text_delta=None, on_tool_block_start=None
    ):
        mock.converse(system, messages, tool_config)  # mirror call for call_args_list inspection
        return next(result_iter)

    mock.converse_streaming = _converse_streaming
    return mock


def make_mock_rag(
    chunks: list[dict] | None = None,
    tool_result_text: str = "[1] Clinical info",
) -> MagicMock:
    """Return a mock RAGService."""
    if chunks is None:
        chunks = [{"text": "Clinical info about diabetes", "uri": "s3://bucket/doc.pdf"}]
    mock = MagicMock()
    mock.tool_spec = {"toolSpec": {"name": "search_clinical_documents", "description": "...", "inputSchema": {"json": {}}}}
    mock.retrieve = AsyncMock(return_value=chunks)
    mock.format_tool_result = MagicMock(return_value=tool_result_text)
    mock.build_sources = MagicMock(return_value=[
        Source(citation="[1]", type="rag", title="Doc", url="https://presigned")
    ])
    return mock


def make_mock_mcp(tool_result: dict | None = None) -> AsyncMock:
    """Return a mock MCPService."""
    if tool_result is None:
        tool_result = {"patients": [{"id": "abc", "first_name": "John"}]}
    mock = MagicMock()
    mock.tool_definitions = [
        {"toolSpec": {"name": "get_patients_by_age", "description": "...", "inputSchema": {"json": {}}}}
    ]
    mock.call_tool = AsyncMock(return_value=tool_result)
    return mock


def end_turn(text: str, raw_content: list | None = None) -> ConverseResult:
    """Construct a ConverseResult for an end_turn response."""
    content = raw_content or [{"text": text}]
    return ConverseResult(
        stop_reason="end_turn",
        text=text,
        raw_message={"role": "assistant", "content": content},
    )


def tool_use(name: str, tool_input: dict, tool_use_id: str = "toolu_01") -> ConverseResult:
    """Construct a ConverseResult for a single tool_use response."""
    return ConverseResult(
        stop_reason="tool_use",
        tool_requests=[ToolRequest(tool_use_id=tool_use_id, name=name, input=tool_input)],
        raw_message={
            "role": "assistant",
            "content": [{"toolUse": {"toolUseId": tool_use_id, "name": name, "input": tool_input}}],
        },
    )


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestQueryRouterProcess:

    async def test_process_returns_query_response_on_end_turn_no_tools(self):
        """process() returns a QueryResponse when Claude ends on the first turn."""
        bedrock = make_mock_bedrock([end_turn("The answer is 42.")])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        result = await router.process("What is the answer?", [])

        assert isinstance(result, QueryResponse)
        assert result.response == "The answer is 42."
        assert result.sources == []

    async def test_process_calls_rag_tool_and_returns_rag_source(self):
        """process() dispatches search_clinical_documents and returns a RAG source."""
        rag = make_mock_rag()
        bedrock = make_mock_bedrock([
            tool_use("search_clinical_documents", {"query": "diabetes treatment"}),
            end_turn("Based on [1], the treatment is..."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=rag, mcp=make_mock_mcp())

        result = await router.process("How is diabetes treated?", [])

        rag.retrieve.assert_awaited_once_with("diabetes treatment")
        assert len(result.sources) == 1
        assert result.sources[0].type == "rag"

    async def test_process_calls_mcp_tool_and_returns_mcp_source(self):
        """process() dispatches an MCP tool and appends a MCP source."""
        mcp = make_mock_mcp({"patients": [{"id": "abc"}]})
        bedrock = make_mock_bedrock([
            tool_use("get_patients_by_age", {"min_age": 60}),
            end_turn("Found 1 patient over 60."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        result = await router.process("Find patients over 60", [])

        mcp.call_tool.assert_awaited_once_with("get_patients_by_age", {"min_age": 60})
        assert len(result.sources) == 1
        assert result.sources[0].type == "mcp"
        assert result.sources[0].title == "get_patients_by_age"

    async def test_process_handles_multiple_tools_in_one_turn(self):
        """process() dispatches multiple tool calls from a single Claude response."""
        rag = make_mock_rag()
        mcp = make_mock_mcp()
        multi_tool_result = ConverseResult(
            stop_reason="tool_use",
            tool_requests=[
                ToolRequest(tool_use_id="toolu_01", name="search_clinical_documents", input={"query": "diabetes"}),
                ToolRequest(tool_use_id="toolu_02", name="get_patients_by_age", input={"min_age": 70}),
            ],
            raw_message={
                "role": "assistant",
                "content": [
                    {"toolUse": {"toolUseId": "toolu_01", "name": "search_clinical_documents", "input": {"query": "diabetes"}}},
                    {"toolUse": {"toolUseId": "toolu_02", "name": "get_patients_by_age", "input": {"min_age": 70}}},
                ],
            },
        )
        bedrock = make_mock_bedrock([multi_tool_result, end_turn("Combined answer.")])
        router = QueryRouter(bedrock=bedrock, rag=rag, mcp=mcp)

        result = await router.process("Diabetes patients over 70?", [])

        rag.retrieve.assert_awaited_once()
        mcp.call_tool.assert_awaited_once()
        assert len(result.sources) == 2

    async def test_process_raises_after_max_iterations(self):
        """process() raises QueryRouterError if Claude never produces end_turn."""
        # Always return tool_use, never end_turn
        always_tool_use = [
            tool_use("get_patients_by_age", {}, f"toolu_{i:02d}")
            for i in range(QueryRouter.MAX_ITERATIONS + 1)
        ]
        bedrock = make_mock_bedrock(always_tool_use)
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        with pytest.raises(QueryRouterError):
            await router.process("Loop forever?", [])

    async def test_process_appends_raw_message_before_tool_results(self):
        """process() appends Claude's raw_message to messages before sending tool results."""
        raw_content = [{"toolUse": {"toolUseId": "toolu_01", "name": "get_patients_by_age", "input": {}}}]
        tool_use_result = ConverseResult(
            stop_reason="tool_use",
            tool_requests=[ToolRequest(tool_use_id="toolu_01", name="get_patients_by_age", input={})],
            raw_message={"role": "assistant", "content": raw_content},
        )
        bedrock = make_mock_bedrock([tool_use_result, end_turn("Done.")])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        await router.process("Find patients", [])

        # Second call to converse() should have the full raw_message dict in the messages list
        second_call_messages = bedrock.converse.call_args_list[1].args[1]
        assistant_messages = [m for m in second_call_messages if m.get("role") == "assistant"]
        assert any(m == {"role": "assistant", "content": raw_content} for m in assistant_messages)

    async def test_process_conversation_history_included_in_first_call(self):
        """process() includes prior conversation history in the first Bedrock call."""
        history = [
            {"role": "user", "content": "What is diabetes?"},
            {"role": "assistant", "content": "Diabetes is a metabolic disorder."},
        ]
        bedrock = make_mock_bedrock([end_turn("Follow-up answer.")])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        await router.process("Tell me more", history)

        first_call_messages = bedrock.converse.call_args_list[0].args[1]
        roles = [m["role"] for m in first_call_messages]
        assert roles.count("user") >= 2
        assert "assistant" in roles

    async def test_process_rag_and_mcp_sources_numbered_sequentially(self):
        """Sources are renumbered [1], [2], [3]... regardless of citations from build_sources."""
        rag = make_mock_rag()
        rag.build_sources.return_value = [
            Source(citation="[9]", type="rag", title="Doc A", url="https://a"),
            Source(citation="[8]", type="rag", title="Doc B", url="https://b"),
        ]
        mcp = make_mock_mcp()
        multi_tool_result = ConverseResult(
            stop_reason="tool_use",
            tool_requests=[
                ToolRequest(tool_use_id="toolu_01", name="search_clinical_documents", input={"query": "q"}),
                ToolRequest(tool_use_id="toolu_02", name="get_patients_by_age", input={}),
            ],
            raw_message={"role": "assistant", "content": []},
        )
        bedrock = make_mock_bedrock([multi_tool_result, end_turn("Combined.")])
        router = QueryRouter(bedrock=bedrock, rag=rag, mcp=mcp)

        result = await router.process("Combined query", [])

        citations = [s.citation for s in result.sources]
        assert citations == ["[1]", "[2]", "[3]"]
        assert result.sources[2].type == "mcp"


@pytest.mark.asyncio
class TestQueryRouterEdgeCases:
    """Edge case tests covering list wrapping, empty results, dispatch failures, and error context."""

    async def test_mcp_list_result_wrapped_in_dict(self):
        """MCP tools that return a list get wrapped in {'results': [...]}."""
        mcp = make_mock_mcp(tool_result=[{"id": "1"}, {"id": "2"}])
        bedrock = make_mock_bedrock([
            tool_use("get_patients_by_age", {"min_age": 60}),
            end_turn("Found patients."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        await router.process("Find elderly patients", [])

        # Second converse() call should contain the wrapped list as a json toolResult
        second_call_messages = bedrock.converse.call_args_list[1].args[1]
        user_msg = [m for m in second_call_messages if m.get("role") == "user"][-1]
        tool_result_block = user_msg["content"][0]["toolResult"]["content"][0]
        assert "json" in tool_result_block
        assert "results" in tool_result_block["json"]
        assert isinstance(tool_result_block["json"]["results"], list)

    async def test_mcp_dict_result_not_wrapped(self):
        """MCP tools that return a dict are passed through without wrapping."""
        mcp = make_mock_mcp(tool_result={"patient": {"id": "abc", "name": "John"}})
        bedrock = make_mock_bedrock([
            tool_use("get_patient_full_info", {"patient_id": "abc"}),
            end_turn("Patient info."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        await router.process("Get patient abc", [])

        second_call_messages = bedrock.converse.call_args_list[1].args[1]
        user_msg = [m for m in second_call_messages if m.get("role") == "user"][-1]
        tool_result_block = user_msg["content"][0]["toolResult"]["content"][0]
        assert "json" in tool_result_block
        assert "patient" in tool_result_block["json"]
        assert "results" not in tool_result_block["json"]

    async def test_both_rag_and_mcp_return_empty(self):
        """When both RAG and MCP return no data, RAG produces no sources and MCP source shows record_count=0."""
        rag = make_mock_rag(chunks=[], tool_result_text="No relevant clinical documents found for this query.")
        rag.build_sources.return_value = []

        mcp = make_mock_mcp(tool_result=[])

        multi_tool_result = ConverseResult(
            stop_reason="tool_use",
            tool_requests=[
                ToolRequest(tool_use_id="toolu_01", name="search_clinical_documents", input={"query": "rare"}),
                ToolRequest(tool_use_id="toolu_02", name="get_patients_by_age", input={}),
            ],
            raw_message={"role": "assistant", "content": []},
        )
        bedrock = make_mock_bedrock([
            multi_tool_result,
            end_turn("No information found."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=rag, mcp=mcp)

        result = await router.process("Find rare condition", [])

        assert result.response == "No information found."
        # RAG produced no sources; MCP source still appears (tool was called) but with record_count=0
        rag_sources = [s for s in result.sources if s.type == "rag"]
        mcp_sources = [s for s in result.sources if s.type == "mcp"]
        assert len(rag_sources) == 0
        assert len(mcp_sources) == 1
        assert mcp_sources[0].metadata["record_count"] == 0

    async def test_dispatch_failure_propagates_through_gather(self):
        """If one tool dispatch raises during gather, the exception propagates."""
        mcp = MagicMock()
        mcp.tool_definitions = [
            {"toolSpec": {"name": "get_patients_by_age", "description": "...", "inputSchema": {"json": {}}}}
        ]
        mcp.call_tool = AsyncMock(side_effect=MCPServiceError("MCP server down"))

        bedrock = make_mock_bedrock([
            tool_use("get_patients_by_age", {"min_age": 60}),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        with pytest.raises(MCPServiceError, match="MCP server down"):
            await router.process("Find patients", [])

    async def test_max_iterations_error_includes_tool_counts(self):
        """QueryRouterError from MAX_ITERATIONS includes MCP and RAG call counts."""
        always_tool_use = [
            tool_use("get_patients_by_age", {}, f"toolu_{i:02d}")
            for i in range(QueryRouter.MAX_ITERATIONS + 1)
        ]
        bedrock = make_mock_bedrock(always_tool_use)
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        with pytest.raises(QueryRouterError, match=r"MCP.*RAG"):
            await router.process("Loop forever?", [])

    async def test_dispatch_missing_query_emits_invalid_tool_input_event(self, monkeypatch):
        event_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)

        router = QueryRouter(bedrock=make_mock_bedrock([]), rag=make_mock_rag(), mcp=make_mock_mcp())
        tr = ToolRequest(tool_use_id="toolu_missing", name="search_clinical_documents", input={})

        result = await router._dispatch(tr)

        assert "Error: 'query' parameter is required" in result["text"]
        invalid_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.dispatch.invalid_tool_input"
        ]
        assert len(invalid_calls) == 1
        fields = invalid_calls[0].kwargs["fields"]
        assert fields["stage"] == "query_router.dispatch"
        assert fields["status"] == "invalid_input"
        assert fields["tool_name"] == "search_clinical_documents"
        assert fields["tool_use_id"] == "toolu_missing"

    async def test_dispatch_empty_query_emits_invalid_tool_input_event(self, monkeypatch):
        event_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)

        router = QueryRouter(bedrock=make_mock_bedrock([]), rag=make_mock_rag(), mcp=make_mock_mcp())
        tr = ToolRequest(tool_use_id="toolu_empty", name="search_clinical_documents", input={"query": ""})

        result = await router._dispatch(tr)

        assert "Error: 'query' parameter is required" in result["text"]
        invalid_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.dispatch.invalid_tool_input"
        ]
        assert len(invalid_calls) == 1


@pytest.mark.asyncio
class TestQueryRouterTelemetry:

    async def test_emits_router_summary_telemetry_on_success(self, monkeypatch):
        event_spy = MagicMock()
        metric_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)
        monkeypatch.setattr(query_router_module, "emit_metric", metric_spy)

        bedrock = make_mock_bedrock([end_turn("The answer is 42.")])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        await router.process("What is the answer?", [])

        completed_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.completed"
        ]
        assert len(completed_calls) == 1

        fields = completed_calls[0].kwargs["fields"]
        assert fields["stage"] == "query_router.process"
        assert fields["status"] == "success"
        assert fields["duration_ms"] >= 0
        assert fields["iteration_count"] == 1
        assert fields["tool_dispatch_count_total"] == 0
        assert fields["rag_call_count"] == 0
        assert fields["mcp_call_count"] == 0
        assert fields["stop_reason"] == "end_turn"

        metric_calls = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.duration_ms"
        ]
        assert len(metric_calls) == 1
        assert metric_calls[0].kwargs["dimensions"]["status"] == "success"

    async def test_emits_dispatch_slow_event_when_threshold_exceeded(self, monkeypatch):
        event_spy = MagicMock()
        metric_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)
        monkeypatch.setattr(query_router_module, "emit_metric", metric_spy)
        monkeypatch.setattr(query_router_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(query_router_module, "stage_timer_elapsed_ms", lambda _: 2500.0)

        bedrock = make_mock_bedrock([
            tool_use("get_patients_by_age", {"min_age": 60}),
            end_turn("Done."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        await router.process("Find patients", [])

        slow_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.iteration.dispatch.slow"
        ]
        assert len(slow_calls) == 1
        slow_call = slow_calls[0]
        assert slow_call.kwargs["level"] == "warning"
        fields = slow_call.kwargs["fields"]
        assert fields["stage"] == "query_router.dispatch"
        assert fields["status"] == "slow"
        assert fields["tool_count"] == 1

    async def test_emits_dispatch_error_and_error_summary(self, monkeypatch):
        event_spy = MagicMock()
        metric_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)
        monkeypatch.setattr(query_router_module, "emit_metric", metric_spy)

        mcp = MagicMock()
        mcp.tool_definitions = [
            {"toolSpec": {"name": "get_patients_by_age", "description": "...", "inputSchema": {"json": {}}}}
        ]
        mcp.call_tool = AsyncMock(side_effect=MCPServiceError("MCP server down"))
        bedrock = make_mock_bedrock([tool_use("get_patients_by_age", {"min_age": 60})])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        with pytest.raises(MCPServiceError, match="MCP server down"):
            await router.process("Find patients", [])

        dispatch_error_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.iteration.dispatch.error"
        ]
        assert len(dispatch_error_calls) == 1
        dispatch_fields = dispatch_error_calls[0].kwargs["fields"]
        assert dispatch_fields["stage"] == "query_router.dispatch"
        assert dispatch_fields["status"] == "error"
        assert dispatch_fields["error_class"] == "MCPServiceError"

        completed_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.completed"
        ]
        assert len(completed_calls) == 1
        completed_fields = completed_calls[0].kwargs["fields"]
        assert completed_fields["stage"] == "query_router.process"
        assert completed_fields["status"] == "error"
        assert completed_fields["duration_ms"] >= 0
        assert completed_fields["error_stage"] == "query_router.dispatch"
        assert completed_fields["error_class"] == "MCPServiceError"

    async def test_does_not_emit_slow_event_when_dispatch_errors(self, monkeypatch):
        event_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)
        monkeypatch.setattr(query_router_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(query_router_module, "stage_timer_elapsed_ms", lambda _: 2500.0)

        mcp = MagicMock()
        mcp.tool_definitions = [
            {"toolSpec": {"name": "get_patients_by_age", "description": "...", "inputSchema": {"json": {}}}}
        ]
        mcp.call_tool = AsyncMock(side_effect=MCPServiceError("MCP server down"))

        bedrock = make_mock_bedrock([tool_use("get_patients_by_age", {"min_age": 60})])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=mcp)

        with pytest.raises(MCPServiceError, match="MCP server down"):
            await router.process("Find patients", [])

        slow_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.iteration.dispatch.slow"
        ]
        assert len(slow_calls) == 0

        error_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.iteration.dispatch.error"
        ]
        assert len(error_calls) == 1

    async def test_iteration_logs_use_info_level(self, monkeypatch):
        info_spy = MagicMock()
        warning_spy = MagicMock()
        monkeypatch.setattr(query_router_module.logger, "info", info_spy)
        monkeypatch.setattr(query_router_module.logger, "warning", warning_spy)

        bedrock = make_mock_bedrock([
            tool_use("get_patients_by_age", {"min_age": 60}),
            end_turn("Done."),
        ])
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        await router.process("Find patients", [])

        assert info_spy.called
        first_info_message = info_spy.call_args_list[0].args[0]
        assert "Claude requested" in first_info_message
        warning_spy.assert_not_called()

    async def test_emits_error_summary_on_max_iterations(self, monkeypatch):
        event_spy = MagicMock()
        metric_spy = MagicMock()
        monkeypatch.setattr(query_router_module, "emit_event", event_spy)
        monkeypatch.setattr(query_router_module, "emit_metric", metric_spy)

        always_tool_use = [
            tool_use("get_patients_by_age", {}, f"toolu_{i:02d}")
            for i in range(QueryRouter.MAX_ITERATIONS)
        ]
        bedrock = make_mock_bedrock(always_tool_use)
        router = QueryRouter(bedrock=bedrock, rag=make_mock_rag(), mcp=make_mock_mcp())

        with pytest.raises(QueryRouterError):
            await router.process("Loop forever?", [])

        completed_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.query.router.completed"
        ]
        assert len(completed_calls) == 1
        fields = completed_calls[0].kwargs["fields"]
        assert fields["stage"] == "query_router.process"
        assert fields["status"] == "error"
        assert fields["duration_ms"] >= 0
        assert fields["error_stage"] == "query_router.max_iterations"
        assert fields["iteration_count"] == QueryRouter.MAX_ITERATIONS
        assert fields["error_class"] == "QueryRouterError"
