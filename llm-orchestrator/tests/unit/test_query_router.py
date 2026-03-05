"""Unit tests for QueryRouter.

TDD cycle — tests are written before the implementation.
All three service dependencies (BedrockService, RAGService, MCPService) are mocked.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from models import ConverseResult, QueryResponse, Source, ToolRequest
from services.mcp_service import MCPServiceError
from services.query_router import QueryRouter, QueryRouterError


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_mock_bedrock(results: list[ConverseResult]) -> AsyncMock:
    """Return a mock BedrockService whose converse() returns results in sequence."""
    mock = AsyncMock()
    mock.converse = AsyncMock(side_effect=results)
    return mock


def make_mock_rag(
    chunks: list[dict] | None = None,
    tool_result_text: str = "[1] Clinical info",
) -> MagicMock:
    """Return a mock RAGService."""
    if chunks is None:
        chunks = [{"text": "Clinical info about diabetes", "uri": "s3://bucket/doc.pdf"}]
    mock = MagicMock()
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
