# Phase 2 Plan: MCP Integration for LLM Orchestrator

## Context

Phase 1 delivered a working RAG pipeline: user asks a question, Bedrock KB retrieves document chunks, Claude generates a cited response. The orchestrator has auth, rate limiting, conversation management, error handling, and 47 tests.

Phase 2 adds structured patient data access via MCP tools. After this work, a user can ask "What medications is patient 12345 on?" and Claude will call the MCP server's database tools to answer — while still using RAG document context for clinical questions. This is the core value proposition: one chat interface for both documents and live data.

Two empty stubs exist: `mcp_service.py` and `query_router.py`. This plan fills them in and makes the necessary changes to surrounding code.

### Key Design Decisions

#### 1. Tool Use vs Manual Classification

Instead of writing a query classifier in `query_router.py` (fragile keyword matching), we use Bedrock Converse API's native **tool_use** feature. Claude decides whether it needs tools based on the query. This is the standard agentic pattern, requires zero classification logic, and scales automatically as new tools are added.

#### 2. RAG as a Tool (Not Pre-Fetched)

RAG document search is exposed as a tool (`search_clinical_documents`) alongside MCP database tools. Claude decides when to search documents, just as it decides when to query patient data. This means:

- Consistent design: all external data access goes through tool_use
- No wasted KB calls on pure data questions
- No irrelevant document context stuffed into messages
- Claude intelligently combines tools (docs + data) for hybrid queries

Trade-off: every query requires at minimum 2 Bedrock calls (Claude requests tool(s), then generates response with results). Accepted for the design consistency and intelligent routing this provides.

---

## Files to Modify

| File | Action | Summary |
| ------ | -------- | --------- |
| `src/services/bedrock_service.py` | Modify | Add tool_use support to converse() |
| `src/services/mcp_service.py` | Implement (currently empty) | HTTP client + tool registry |
| `src/services/query_router.py` | Implement (currently empty) | Agentic orchestration loop |
| `src/services/rag_service.py` | Simplify | Extract retrieval from response generation |
| `src/models.py` | Modify | Add metadata to Source, add ConverseResult |
| `src/main.py` | Modify | Wire QueryRouter, add MCP_SERVER_URL config |
| `src/services/__init__.py` | Modify | Update exports |
| `tests/unit/test_bedrock_service.py` | Modify | Add tool_use tests |
| `tests/unit/test_mcp_service.py` | Create | MCPService unit tests |
| `tests/unit/test_query_router.py` | Create | Orchestration loop tests |
| `tests/unit/test_rag_service.py` | Modify | Update for simplified RAG interface |
| `tests/integration/test_query.py` | Modify | Add MCP integration scenarios |

---

## Step 1: Fix Existing Bug — RAGServiceError Not Caught

**File:** `src/main.py` (lines 259-263)

Currently only `BedrockServiceError` is caught. `RAGServiceError` propagates as 500.

Add `RAGServiceError` import and catch block alongside `BedrockServiceError`:

```python
from services.rag_service import RAGService, RAGServiceError

# In query_endpoint:
except (BedrockServiceError, RAGServiceError):
    logger.error("Upstream error for conversation %s", conv_id)
    raise HTTPException(status_code=502, detail="Upstream AI service error")
```

Add one test: mock `rag_service.query` to raise `RAGServiceError`, assert 502.

---

## Step 2: Add ConverseResult Model + Enhance Source

**File:** `src/models.py`

Add a `ConverseResult` dataclass for BedrockService return values:

```python
from dataclasses import dataclass, field

@dataclass
class ToolRequest:
    tool_use_id: str
    name: str
    input: dict

@dataclass
class ConverseResult:
    stop_reason: str                           # "end_turn" or "tool_use"
    text: str = ""                             # populated when stop_reason == "end_turn"
    tool_requests: list[ToolRequest] = field(default_factory=list)  # populated when "tool_use"
    raw_message: dict = field(default_factory=dict)  # full assistant message for conversation threading
```

Add `metadata` field to `Source` (additive, non-breaking):

```python
class Source(BaseModel):
    citation: str = Field(..., pattern=r"^\[\d+\]$", examples=["[1]"])
    type: Literal["rag", "mcp"]
    title: str
    uri: str = ""
    url: str = ""
    metadata: dict = Field(default_factory=dict)
```

Note: `uri` and `url` get default empty strings so MCP sources don't need to provide them.

---

## Step 3: Enhance BedrockService for Tool Use

**File:** `src/services/bedrock_service.py`

Add a `converse()` method alongside existing `invoke()` (keeps backward compat):

```python
async def converse(
    self,
    system_prompt: str,
    messages: list[dict],
    tool_config: dict | None = None,
) -> ConverseResult:
```

Logic:

- Convert messages to Bedrock format (same as current `invoke`)
- If `tool_config` provided, pass as `toolConfig` kwarg to `client.converse()`
- Parse response: check `stopReason`
  - `"end_turn"` → extract text, return `ConverseResult(stop_reason="end_turn", text=...)`
  - `"tool_use"` → extract `toolUse` blocks from content, return `ConverseResult(stop_reason="tool_use", tool_requests=[...])`
- Store `raw_message` (the full assistant message dict) for conversation threading — needed to send tool results back
- Raise `BedrockServiceError` on `ClientError` or malformed response (same pattern as `invoke`)

The existing `invoke()` method stays unchanged. RAGService (simplified in Step 5) can still use `invoke()` directly if needed, or we migrate it to use `converse()` through the QueryRouter.

**Key Bedrock API shapes** (from AWS docs):

Tool config format:

```python
tool_config = {
    "tools": [{
        "toolSpec": {
            "name": "get_patient",
            "description": "...",
            "inputSchema": {"json": {"type": "object", "properties": {...}}}
        }
    }]
}
```

Tool use response:

```python
response["stopReason"] == "tool_use"
response["output"]["message"]["content"][i]["toolUse"] == {
    "toolUseId": "...", "name": "...", "input": {...}
}
```

Tool result message (sent back as a user message):

```python
{"role": "user", "content": [{"toolResult": {
    "toolUseId": "...",
    "content": [{"json": {...}}]
}}]}
```

---

## Step 4: Implement MCPService

**File:** `src/services/mcp_service.py`

Two responsibilities: tool registry and HTTP execution.

### Tool Registry

A list of tool definitions, each containing:

- Bedrock `toolSpec` dict (name, description, input schema) — what Claude sees
- HTTP endpoint info (path, method) — how orchestrator executes it

Configured at startup with the MCP_SERVER_URL base. Example tool definition:

```python
TOOL_DEFINITIONS = [
    {
        "spec": {
            "toolSpec": {
                "name": "get_patient",
                "description": "Look up a patient by ID. Returns demographics, current medications, and recent lab results.",
                "inputSchema": {
                    "json": {
                        "type": "object",
                        "properties": {
                            "patient_id": {"type": "string", "description": "The patient ID"}
                        },
                        "required": ["patient_id"]
                    }
                }
            }
        },
        "endpoint": "/patients/{patient_id}",
        "method": "GET",
    },
]
```

The registry is defined in code. Easy to update as Sebastian adds tools. A discovery endpoint can be added later.

### HTTP Client

```python
class MCPService:
    def __init__(self, base_url: str):
        self._base_url = base_url
        self._client = httpx.AsyncClient(base_url=base_url, timeout=30.0)

    def get_tool_config(self) -> dict:
        """Return Bedrock-compatible toolConfig dict for all registered tools."""

    async def execute_tool(self, name: str, tool_input: dict) -> dict:
        """Execute a tool by name. Returns result dict for Bedrock toolResult."""

    async def health_check(self) -> bool:
        """Check if MCP server is reachable."""

    async def close(self):
        """Close the httpx client."""
```

`execute_tool` maps tool name → endpoint template, substitutes path params from input, makes the HTTP call, returns the JSON response wrapped in Bedrock's `toolResult` format.

Error handling:

- `httpx.TimeoutException` → return error toolResult (Claude sees "tool timed out")
- `httpx.ConnectError` → return error toolResult (Claude sees "tool unavailable")
- Non-2xx response → return error toolResult with status message
- These are **not** raised as exceptions — they're returned to Claude as error results so it can gracefully tell the user

### MCPServiceError

A new exception class for truly unrecoverable errors (e.g., invalid tool name that shouldn't happen). Distinct from tool execution failures which are handled gracefully.

---

## Step 5: Refactor RAGService to Retrieval-Only Tool

**File:** `src/services/rag_service.py`

Currently `RAGService.query()` does retrieval AND response generation (calls BedrockService.invoke). In Phase 2, RAG becomes a tool that Claude calls via tool_use. RAGService becomes a pure retrieval service — it fetches chunks and formats results, nothing more.

Refactor `RAGService`:

- Make `retrieve(query)` public (currently `_retrieve`) → returns list of chunks
- Make `build_sources(chunks)` public (currently `_build_sources`) → builds Source objects
- Add `format_tool_result(chunks)` → formats chunks as a tool result for Bedrock:

  ```python
  def format_tool_result(self, chunks: list[dict]) -> dict:
      """Format retrieved chunks as a Bedrock tool result."""
      return {
          "documents": [
              {
                  "ref": f"[{i + 1}]",
                  "title": _uri_to_title(chunk["uri"]),
                  "text": chunk["text"],
              }
              for i, chunk in enumerate(chunks)
          ]
      }
  ```

- Keep `_presign()` and `_uri_to_title()` as internal helpers
- **Remove** `query()` method — replaced by QueryRouter's orchestration
- **Remove** `_SYSTEM_PROMPT` — moves to QueryRouter
- **Remove** `_build_context_block()` — no longer needed (context goes via tool results, not user message)
- **Remove** BedrockService dependency from constructor — RAGService no longer calls Claude directly

New constructor: `RAGService(region, kb_id, client=None, s3_client=None)` — no more bedrock_service param.

Add a Bedrock tool definition constant for the QueryRouter to use:

```python
RAG_TOOL_SPEC = {
    "toolSpec": {
        "name": "search_clinical_documents",
        "description": (
            "Search the clinical knowledge base for relevant documentation, "
            "guidelines, protocols, and reference material. Use this when the "
            "user asks about medical conditions, treatment guidelines, clinical "
            "procedures, or general healthcare information."
        ),
        "inputSchema": {
            "json": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query to find relevant clinical documents",
                    }
                },
                "required": ["query"],
            }
        },
    }
}
```

---

## Step 6: Implement QueryRouter (Agentic Orchestration Loop)

**File:** `src/services/query_router.py`

This is the core of Phase 2. Replaces the direct `rag_service.query()` call in main.py. The QueryRouter is the orchestration layer that knows about ALL available tools (both RAG and MCP), dispatches tool requests to the right service, and manages the multi-turn conversation with Bedrock.

```python
class QueryRouter:
    MAX_TOOL_ITERATIONS = 3  # prevent infinite loops

    def __init__(self, bedrock: BedrockService, rag: RAGService | None = None, mcp: MCPService | None = None):
        ...

    async def process(self, query: str, conversation_history: list[dict]) -> QueryResponse:
        """Full orchestration: Claude decides tools → execute → response."""
```

### Tool Registration

The QueryRouter builds a unified tool config from available sources:

- **RAG tool**: Registered if RAGService is available (from `rag_service.RAG_TOOL_SPEC`)
- **MCP tools**: Registered if MCPService is available (from `mcp.get_tool_specs()`)

```python
def _build_tool_config(self) -> dict:
    tools = []
    if self._rag:
        tools.append(RAG_TOOL_SPEC)
    if self._mcp:
        tools.extend(self._mcp.get_tool_specs())
    return {"tools": tools}
```

### Tool Dispatch

When Claude requests a tool, the QueryRouter routes it:

- `"search_clinical_documents"` → `self._rag.retrieve(query)` → format as tool result
- Any other tool name → `self._mcp.execute_tool(name, input)` → already formatted

This keeps RAG execution local (no HTTP) while MCP tools go through HTTP to the MCP server.

### Process Flow

```text
1. Build messages = [...conversation_history, {"role": "user", "content": query}]
   (No RAG context pre-loaded — Claude will request it via tool if needed)

2. Build tool config (RAG tool always included, MCP tools if available)

3. Call bedrock.converse(system_prompt, messages, tool_config)

4. LOOP (max MAX_TOOL_ITERATIONS):
   If result.stop_reason == "end_turn" → break
   If result.stop_reason == "tool_use":
     a. Append result.raw_message to messages (assistant's tool request)
     b. For each tool request, dispatch to the right service:
        - "search_clinical_documents" → rag.retrieve() → rag.format_tool_result()
        - anything else → mcp.execute_tool()
     c. Execute tools in parallel (asyncio.gather) when multiple requested
     d. Build toolResult user message with all results, append to messages
     e. Track which tools were called and their results (for source building)
     f. Call bedrock.converse() again with updated messages + tool_config

5. Build sources from tools that were actually called:
   - RAG chunks → rag.build_sources(chunks) with type="rag", presigned URLs
   - MCP results → Source(type="mcp", title=tool_name, metadata={result_data})
   - Number citations sequentially: [1], [2], ... across all sources

6. Return QueryResponse(conversation_id="", response=result.text, sources=all_sources)
```

### System Prompt

Moves here from rag_service.py. One prompt for the tool_use paradigm:

```python
_SYSTEM_PROMPT = (
    "You are a helpful healthcare information assistant. "
    "You have access to tools for searching clinical documentation "
    "and querying structured patient data.\n\n"
    "Guidelines:\n"
    "- Use the search_clinical_documents tool to find relevant clinical "
    "guidelines, protocols, and reference material.\n"
    "- Use the database tools when the user asks about specific patient data.\n"
    "- When citing document sources, use the [N] reference markers "
    "provided in the search results.\n"
    "- You may call multiple tools if a question requires both documents "
    "and patient data.\n"
    "- If the tools cannot answer the question, say so clearly.\n"
    "- Never speculate about patient data — only report what tools return."
)
```

### Graceful Degradation

- If MCP service is None (not configured) → tools = [search_clinical_documents] only
- If MCP health check fails at startup → log warning, register RAG tool only
- If a tool execution fails → error result sent to Claude, Claude tells user gracefully
- If max iterations reached → return whatever Claude has so far
- If no tools at all (no KB configured, no MCP) → return 503 from main.py

---

## Step 7: Wire Into main.py

**File:** `src/main.py`

### Lifespan Changes

```python
# Read config
mcp_server_url = os.getenv("MCP_SERVER_URL", "")

# Initialize services
bedrock_svc = BedrockService(region=aws_region, model_id=bedrock_model_id)

rag_svc = None
if bedrock_kb_id:
    rag_svc = RAGService(region=aws_region, kb_id=bedrock_kb_id)  # no more bedrock_service param
    logger.info("RAG service initialized (kb=%s)", bedrock_kb_id)

mcp_svc = None
if mcp_server_url:
    mcp_svc = MCPService(base_url=mcp_server_url)
    if await mcp_svc.health_check():
        logger.info("MCP service connected at %s", mcp_server_url)
    else:
        logger.warning("MCP server at %s unreachable — MCP tools disabled", mcp_server_url)
        mcp_svc = None

# Need at least one tool source (RAG or MCP) to be useful
if bedrock_model_id and (rag_svc or mcp_svc):
    app.state.query_router = QueryRouter(bedrock=bedrock_svc, rag=rag_svc, mcp=mcp_svc)
else:
    app.state.query_router = None
    logger.warning("No tool sources configured — query endpoint unavailable")
```

### Endpoint Changes

Replace `rag_service.query()` with `query_router.process()`:

```python
async def query_endpoint(...):
    router = request.app.state.query_router
    if router is None:
        raise HTTPException(status_code=503, detail="Query service is not configured")

    # ... conversation management unchanged ...

    result = await router.process(body.query, history)
    result.conversation_id = conv_id

    # ... store in conversation manager unchanged ...
```

### Error Handling

Add `MCPServiceError` to imports. The query endpoint catches:

- `BedrockServiceError` → 502
- `RAGServiceError` → 502
- `MCPServiceError` → 502 (for unrecoverable MCP errors; normal tool failures are handled gracefully inside QueryRouter)

### Shutdown

Close the httpx client in lifespan teardown:

```python
finally:
    if mcp_svc:
        await mcp_svc.close()
```

---

## Step 8: Update Exports

**File:** `src/services/__init__.py`

```python
from services.bedrock_service import BedrockService, BedrockServiceError
from services.rag_service import RAGService, RAGServiceError
from services.mcp_service import MCPService, MCPServiceError
from services.query_router import QueryRouter

__all__ = [
    "BedrockService", "BedrockServiceError",
    "RAGService", "RAGServiceError",
    "MCPService", "MCPServiceError",
    "QueryRouter",
]
```

---

## Testing Strategy

### Unit Tests

**test_bedrock_service.py** — Add tests for new `converse()` method:

- Tool config passed through to `client.converse()` kwargs
- `stop_reason == "end_turn"` returns text in ConverseResult
- `stop_reason == "tool_use"` returns ToolRequests in ConverseResult
- `raw_message` preserved for conversation threading
- `ClientError` raises `BedrockServiceError` (same as invoke)
- No tools provided → `toolConfig` kwarg omitted
- Mock pattern: extend `make_mock_client()` with tool_use response variant

**test_mcp_service.py** (new) — MCPService tests:

- `get_tool_config()` returns valid Bedrock toolConfig structure
- `execute_tool("get_patient", {"patient_id": "123"})` makes correct HTTP call
- Unknown tool name raises `MCPServiceError`
- `httpx.TimeoutException` → error toolResult (not an exception)
- `httpx.ConnectError` → error toolResult (not an exception)
- Non-2xx HTTP response → error toolResult with status
- `health_check()` returns True on 200, False on connection error
- Mock pattern: `respx` library or `unittest.mock.patch` on httpx.AsyncClient

**test_query_router.py** (new) — Orchestration loop tests:

- Tool config assembly: RAG tool always included, MCP tools added when available
- RAG-only flow: Claude calls search_clinical_documents, retrieves chunks, generates response
- MCP-only flow: Claude calls database tool, gets patient data, generates response
- Hybrid flow: Claude calls both RAG and MCP tools in one request, parallel execution
- Tool dispatch: "search_clinical_documents" routes to RAGService, other names route to MCPService
- Multiple tool calls in one response: all executed via asyncio.gather, all results sent back
- Max iterations: stops after MAX_TOOL_ITERATIONS, returns partial response
- MCP tool failure: error result sent to Claude, Claude responds gracefully
- RAG retrieval failure: error result sent to Claude, Claude says it can't search documents
- Source assembly: RAG sources (with presigned URLs) + MCP sources (with metadata), numbered sequentially
- No tools needed: Claude answers directly without calling any tools (end_turn on first call)
- Mock pattern: AsyncMock for BedrockService.converse(), AsyncMock for MCPService.execute_tool(), AsyncMock for RAGService.retrieve()

**test_rag_service.py** — Update for simplified interface:

- Remove tests for `query()` method (no longer exists)
- Keep/update tests for `retrieve()`, `build_sources()`, `format_tool_result()`
- Add tests for `RAG_TOOL_SPEC` structure (valid Bedrock tool definition)
- Remove BedrockService mock (no longer a dependency)

### Integration Tests

**test_query.py** — Update existing + add new scenarios:

- Replace `mock_rag` fixture with `mock_router` fixture (mocks `app.state.query_router`)
- Existing test cases still pass (same API contract, same response shape)
- New test: MCP-enhanced response includes sources with `type: "mcp"`
- New test: Router raises BedrockServiceError → 502
- New test: Router raises MCPServiceError → 502

---

## Cross-Team Coordination

### Sebastian (MCP Server) — Must Do

For end-to-end demo, the orchestrator needs at minimum:

1. **One working GET endpoint** (e.g., `GET /patients/{patient_id}`) returning JSON
2. **A health endpoint** (`GET /health`) returning 200
3. **Agreed-upon response shapes** — what fields does each tool return?

The orchestrator can be fully built and tested with mocks. But the demo needs a real MCP server with at least one tool. Even hardcoded/seeded data is fine.

### Paul/Hunter (Frontend) — Should Do

1. **Align Source interface** — Update `chat-ui/src/services/orchestrator.ts` to match the backend:
   - `title` instead of `description`
   - Add `uri`, `url` fields
   - Add `metadata` field
   - This is a ~10 line change

   **Why:** Without this, sources don't render correctly. The mismatch may already be causing issues with RAG sources. MCP sources will definitely not display properly.

2. **Optional: Differentiate source types in UI** — Show a document icon for `type: "rag"` and a database icon for `type: "mcp"`. Low effort, nice visual cue.

---

## Verification

### Local Testing (No AWS Required)

```bash
# Run unit tests in container
docker exec capstone-orchestrator python -m pytest tests/unit/ --tb=short -q

# Run integration tests
docker exec capstone-orchestrator python -m pytest tests/integration/ --tb=short -q

# Run all tests with coverage
docker exec capstone-orchestrator python -m pytest --cov=src --tb=short -q
```

### End-to-End (Requires Running Services)

1. Start all services: `docker compose up -d` from `infra/docker/`
2. Health check: `curl http://localhost:8080/health`
3. Document query — Claude should call `search_clinical_documents`:

   ```bash
   curl -X POST http://localhost:8080/api/query \
     -H "Content-Type: application/json" \
     -d '{"query": "What is diabetes?"}'
   ```

   Expected: sources with `type: "rag"`, inline [1] [2] citations
4. Data query (requires MCP server running) — Claude should call MCP tool:

   ```bash
   curl -X POST http://localhost:8080/api/query \
     -H "Content-Type: application/json" \
     -d '{"query": "What medications is patient 12345 on?"}'
   ```

   Expected: Claude calls `get_patient` tool, sources with `type: "mcp"`
5. Hybrid query — Claude should call both tools:

   ```bash
   curl -X POST http://localhost:8080/api/query \
     -H "Content-Type: application/json" \
     -d '{"query": "What are the guidelines for treating diabetes, and does patient 12345 follow them?"}'
   ```

   Expected: Both tool types called, sources include both `type: "rag"` and `type: "mcp"`

---

## Implementation Order Summary

1. Fix RAGServiceError bug (quick win, independent)
2. Add ConverseResult model + enhance Source model
3. Enhance BedrockService with `converse()` method
4. Implement MCPService (HTTP client + tool registry)
5. Simplify RAGService (retrieval-only, remove response generation)
6. Implement QueryRouter (agentic orchestration loop)
7. Wire into main.py (endpoint + lifespan)
8. Update all tests
