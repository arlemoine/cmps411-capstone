"""Unit tests for MCPService.

TDD cycle — tests are written before the implementation.
Uses httpx transport mocking to avoid real HTTP calls.
"""

import json
import pytest
import httpx
from unittest.mock import MagicMock

import services.mcp_service as mcp_module
from services.mcp_service import MCPService, MCPServiceError, _TOOL_REGISTRY


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_mock_transport(status_code: int = 200, body: dict | None = None) -> httpx.MockTransport:
    """Return an httpx MockTransport that returns a fixed response."""
    if body is None:
        body = {"patients": [{"id": "abc", "first_name": "John"}]}
    response_bytes = json.dumps(body).encode()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=status_code, content=response_bytes)

    return httpx.MockTransport(handler)


def make_capturing_transport() -> tuple[httpx.MockTransport, list[httpx.Request]]:
    """Return a transport that captures requests and returns 200."""
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, content=b'{"ok": true}')

    return httpx.MockTransport(handler), captured


def make_service(transport: httpx.MockTransport) -> MCPService:
    """Create an MCPService with an injected mock httpx client."""
    client = httpx.AsyncClient(base_url="http://mcp-server:8000", transport=transport)
    return MCPService(base_url="http://mcp-server:8000", client=client)


# ── Tests: tool_definitions ────────────────────────────────────────────────────


class TestMCPServiceToolDefinitions:

    def test_tool_definitions_returns_list(self):
        """tool_definitions is a non-empty list of Bedrock toolSpec dicts."""
        service = MCPService(base_url="http://mcp-server:8000")
        defs = service.tool_definitions
        assert isinstance(defs, list)
        assert len(defs) > 0

    def test_tool_definitions_count_matches_registry(self):
        """tool_definitions has one entry per registry entry."""
        service = MCPService(base_url="http://mcp-server:8000")
        assert len(service.tool_definitions) == len(_TOOL_REGISTRY)

    def test_tool_definitions_includes_expected_tools(self):
        """tool_definitions includes all 11 expected VA healthcare tool names."""
        expected_names = {
            "get_patients_by_age",
            "get_all_patients",
            "get_patient_full_info",
            "search_veterans_by_exposure",
            "get_patient_sc_disabilities",
            "find_high_priority_veterans_overdue",
            "check_presumptive_eligibility",
            "get_sc_determination_queue",
            "get_sc_clinical_reminders",
            "search_veterans_by_condition_exposure",
            "get_veteran_military_summary",
        }
        service = MCPService(base_url="http://mcp-server:8000")
        actual_names = {d["toolSpec"]["name"] for d in service.tool_definitions}
        assert actual_names == expected_names

    def test_tool_definitions_each_spec_has_required_fields(self):
        """Each tool definition has name, description, and inputSchema fields."""
        service = MCPService(base_url="http://mcp-server:8000")
        for spec in service.tool_definitions:
            assert "toolSpec" in spec
            ts = spec["toolSpec"]
            assert "name" in ts
            assert "description" in ts
            assert "inputSchema" in ts


# ── Tests: call_tool() — URL construction ─────────────────────────────────────


@pytest.mark.asyncio
class TestMCPServiceCallToolURLs:

    async def test_query_param_tool_sends_params_in_query_string(self):
        """call_tool() for a query-param tool sends all inputs as query params."""
        transport, captured = make_capturing_transport()
        service = make_service(transport)

        await service.call_tool("get_patients_by_age", {"min_age": 60, "max_age": 80})

        assert len(captured) == 1
        req = captured[0]
        assert req.url.path == "/tools/get_patients_by_age"
        assert "min_age=60" in str(req.url)
        assert "max_age=80" in str(req.url)

    async def test_path_param_tool_interpolates_patient_id_into_url(self):
        """call_tool() for a path-param tool inserts patient_id into the URL path."""
        transport, captured = make_capturing_transport()
        service = make_service(transport)

        await service.call_tool("get_patient_full_info", {"patient_id": "abc-123"})

        req = captured[0]
        assert "/tools/get_patient_full_info/abc-123" == req.url.path

    async def test_hybrid_tool_uses_path_and_query_params(self):
        """check_presumptive_eligibility has patient_id as path + icd10_code as query."""
        transport, captured = make_capturing_transport()
        service = make_service(transport)

        await service.call_tool(
            "check_presumptive_eligibility",
            {"patient_id": "uuid-xyz", "icd10_code": "E11.9"},
        )

        req = captured[0]
        assert "/tools/check_presumptive_eligibility/uuid-xyz" == req.url.path
        assert "icd10_code=E11.9" in str(req.url)
        assert "patient_id" not in str(req.url.params)

    async def test_path_param_not_included_in_query_string(self):
        """patient_id should appear only in the path, never as a query param."""
        transport, captured = make_capturing_transport()
        service = make_service(transport)

        await service.call_tool("get_veteran_military_summary", {"patient_id": "test-id"})

        req = captured[0]
        assert "patient_id" not in str(req.url.params)
        assert "test-id" in req.url.path


# ── Tests: call_tool() — responses and errors ──────────────────────────────────


@pytest.mark.asyncio
class TestMCPServiceCallToolErrors:

    async def test_call_tool_returns_json_on_success(self):
        """call_tool() returns parsed JSON dict on a 200 response."""
        body = {"patients": [{"id": "abc", "name": "John"}]}
        service = make_service(make_mock_transport(200, body))

        result = await service.call_tool("get_patients_by_age", {"min_age": 30})

        assert result == body

    async def test_call_tool_raises_on_unknown_tool_name(self):
        """call_tool() raises MCPServiceError immediately for unrecognized tool names."""
        service = MCPService(base_url="http://mcp-server:8000")

        with pytest.raises(MCPServiceError, match="Unknown tool"):
            await service.call_tool("nonexistent_tool", {})

    async def test_call_tool_raises_on_http_404(self):
        """call_tool() raises MCPServiceError when the MCP server returns 404."""
        service = make_service(make_mock_transport(404, {"detail": "Not found"}))

        with pytest.raises(MCPServiceError):
            await service.call_tool("get_patients_by_age", {})

    async def test_call_tool_raises_on_http_500(self):
        """call_tool() raises MCPServiceError when the MCP server returns 500."""
        service = make_service(make_mock_transport(500, {"detail": "Server error"}))

        with pytest.raises(MCPServiceError):
            await service.call_tool("get_sc_clinical_reminders", {})

    async def test_call_tool_raises_on_connection_error(self):
        """call_tool() raises MCPServiceError when the HTTP connection fails."""
        def failing_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection refused")

        client = httpx.AsyncClient(
            base_url="http://mcp-server:8000",
            transport=httpx.MockTransport(failing_handler),
        )
        service = MCPService(base_url="http://mcp-server:8000", client=client)

        with pytest.raises(MCPServiceError):
            await service.call_tool("get_patients_by_age", {})


# ── Tests: close() ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
class TestMCPServiceClose:

    async def test_close_closes_the_http_client(self):
        """close() closes the underlying httpx client without raising."""
        service = MCPService(base_url="http://mcp-server:8000")
        # Should complete without error
        await service.close()

    async def test_close_does_not_close_externally_injected_client(self):
        """close() leaves an injected client open — caller owns it."""
        from unittest.mock import AsyncMock, MagicMock
        mock_client = MagicMock(spec=httpx.AsyncClient)
        mock_client.aclose = AsyncMock()
        service = MCPService(base_url="http://mcp-server:8000", client=mock_client)

        await service.close()

        mock_client.aclose.assert_not_called()


# ── Tests: call_tool() — input validation ─────────────────────────────────────


@pytest.mark.asyncio
class TestMCPServiceCallToolValidation:

    async def test_missing_path_param_raises_mcp_service_error(self):
        """call_tool() raises MCPServiceError when a required path param is absent."""
        service = MCPService(base_url="http://mcp-server:8000")

        with pytest.raises(MCPServiceError, match="patient_id"):
            await service.call_tool("get_patient_full_info", {})


@pytest.mark.asyncio
class TestMCPServiceObservability:

    async def test_call_tool_success_emits_duration_event_and_metric(self, monkeypatch):
        """Successful MCP calls emit completion telemetry with tool attribution."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(mcp_module, "emit_event", event_spy)
        monkeypatch.setattr(mcp_module, "emit_metric", metric_spy)
        monkeypatch.setattr(mcp_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(mcp_module, "stage_timer_elapsed_ms", lambda _start: 13.0)

        service = make_service(make_mock_transport(200, {"patients": [{"id": "abc"}]}))
        result = await service.call_tool("get_patients_by_age", {"min_age": 50})

        assert "patients" in result
        metric_calls = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.mcp.duration_ms"
        ]
        assert metric_calls
        dims = metric_calls[-1].kwargs["dimensions"]
        assert dims["status"] == "success"
        assert dims["tool_name"] == "get_patients_by_age"

        event_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.mcp.call_tool.completed"
        ]
        assert event_calls
        fields = event_calls[-1].kwargs["fields"]
        assert fields["stage"] == "mcp.call_tool"
        assert fields["status"] == "success"
        assert fields["duration_ms"] >= 0
        assert fields["tool_name"] == "get_patients_by_age"

    async def test_call_tool_http_error_emits_error_event_and_metric(self, monkeypatch):
        """HTTP failures emit error telemetry before MCPServiceError is raised."""
        event_spy = MagicMock()
        metric_spy = MagicMock()

        monkeypatch.setattr(mcp_module, "emit_event", event_spy)
        monkeypatch.setattr(mcp_module, "emit_metric", metric_spy)
        monkeypatch.setattr(mcp_module, "stage_timer_start", lambda: 0.0)
        monkeypatch.setattr(mcp_module, "stage_timer_elapsed_ms", lambda _start: 8.0)

        service = make_service(make_mock_transport(500, {"detail": "Server error"}))
        with pytest.raises(MCPServiceError):
            await service.call_tool("get_sc_clinical_reminders", {})

        metric_calls = [
            c for c in metric_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.mcp.duration_ms"
        ]
        assert metric_calls
        dims = metric_calls[-1].kwargs["dimensions"]
        assert dims["status"] == "error"
        assert dims["error_class"] == "MCPServiceError"

        event_calls = [
            c for c in event_spy.call_args_list
            if c.args and c.args[0] == "orchestrator.mcp.call_tool.completed"
        ]
        assert event_calls
        fields = event_calls[-1].kwargs["fields"]
        assert fields["stage"] == "mcp.call_tool"
        assert fields["status"] == "error"
        assert fields["duration_ms"] >= 0
        assert fields["error_class"] == "MCPServiceError"
