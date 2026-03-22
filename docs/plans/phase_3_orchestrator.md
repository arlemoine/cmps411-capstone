# Phase 3 Plan: Production Hardening for LLM Orchestrator

## Context

Phase 1 delivered a RAG pipeline with auth, rate limiting, conversation management, and error handling. Phase 2 added agentic query routing via Bedrock tool_use — Claude dynamically calls RAG and MCP tools, and the QueryRouter manages the multi-turn loop. 118 tests cover the full stack.

Phase 3 makes the orchestrator production-ready: persistent storage, user identity, streaming responses, audit logging, permanent document URLs, and a document upload endpoint. These are independent features organized into PRs that can be merged incrementally.

### What stays in Phase 2

Three items from the backlog are Phase 2 polish — they harden the existing agentic loop and belong on the current `features/phase2-orchestrator-mcp-routing` branch before it merges:

- **System prompt + response verbosity** — tune `_SYSTEM_PROMPT` in `query_router.py` to calibrate response length to query complexity
- **Bedrock throttling retry** — add exponential backoff in `bedrock_service.converse()` for `ThrottlingException`
- **502 conversation_id fix** — include `conversation_id` in error responses so clients can retry on the same conversation after mid-conversation failures

---

## PR 1: Orchestrator Database + Conversation Persistence

**Goal:** Replace the in-memory `ConversationManager` with PostgreSQL-backed storage so conversations survive container restarts.

### Database Setup

Add a PostgreSQL instance for the orchestrator (separate from the MCP server's database). In local development, this is a second Postgres container in `docker-compose.yml`. In production, a second RDS instance or a schema in the existing RDS.

Environment variables:

```bash
ORCHESTRATOR_DB_URL=postgresql+asyncpg://user:pass@orch-db:5432/orchestrator
```

### Schema

```sql
CREATE TABLE conversations (
    id          TEXT PRIMARY KEY,          -- conv_<12hex>
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    id              SERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content         TEXT NOT NULL,
    sources         JSONB,                -- NULL for user messages
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_messages_conversation ON messages(conversation_id, id);
```

Conversations and messages are separate tables so message history can be queried efficiently and individual messages can be referenced by audit logs.

### Database Implementation

**New file: `src/database.py`**

- SQLAlchemy async engine + session factory
- `init_db()` called during lifespan startup — creates tables if not present
- `get_session()` async context manager for request-scoped sessions

**Refactor: `src/conversation_manager.py`**

Replace the in-memory dict with async DB operations. The public API stays the same (`create_conversation`, `add_message`, `get_history`, `cleanup_old_conversations`) so `main.py` changes are minimal.

Key changes:

- `create_conversation()` → `INSERT INTO conversations`
- `add_message()` → `INSERT INTO messages`
- `get_history()` → `SELECT FROM messages WHERE conversation_id = ? ORDER BY id`
- `cleanup_old_conversations()` → `DELETE FROM conversations WHERE updated_at < ?` (cascade deletes messages)
- Sliding window (MAX_HISTORY_MESSAGES = 10) moves from storage-level trimming to query-level: always store all messages, but `get_history()` returns only the most recent N for the Bedrock context window

**Dependencies:** `sqlalchemy[asyncio]`, `asyncpg`

**Lifespan changes in `main.py`:**

```python
from database import init_db, get_engine

# In lifespan:
engine = await init_db(os.getenv("ORCHESTRATOR_DB_URL", ""))
if engine:
    conversation_manager = ConversationManager(engine)
else:
    conversation_manager = ConversationManager()  # fallback to in-memory
    logger.warning("No ORCHESTRATOR_DB_URL — conversations are in-memory only")
```

### Graceful Fallback

If `ORCHESTRATOR_DB_URL` is not set, fall back to the current in-memory implementation. This keeps local development friction-free — you only need the DB when you want persistence.

### Testing

- Unit tests mock the async session
- Integration tests use an in-memory SQLite or a test Postgres container
- Existing `test_conversation_manager.py` tests should pass against both backends

### Cross-Team (Infra)

Adriean needs to:

1. Add a second Postgres service to `docker-compose.yml`
2. Add `ORCHESTRATOR_DB_URL` to `.env.example`
3. For production: provision an RDS instance or schema for the orchestrator

---

## PR 2: User Identity + Profiles

**Goal:** Associate conversations with users. Enable per-user settings and saved data.

**Depends on:** PR 1 (database must exist)

### User Schema

```sql
CREATE TABLE users (
    id          TEXT PRIMARY KEY,          -- user_<uuid>
    display_name TEXT,
    settings    JSONB NOT NULL DEFAULT '{}',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE conversations ADD COLUMN user_id TEXT REFERENCES users(id);
CREATE INDEX idx_conversations_user ON conversations(user_id, updated_at DESC);
```

### Design Decisions Needed

- **How are users identified?** Options:
  - API key maps to a user (simplest: one key = one user)
  - Frontend sends a user ID header (requires frontend auth)
  - JWT tokens (most proper, most complex)
- **What settings are stored?** Start minimal — response length preference, preferred tools, etc. Schema uses JSONB so it's flexible.
- **Saved files?** Deferred. Store metadata in a `saved_items` table later; actual files go to S3.

### Endpoints

```text
POST   /api/users                     — Create user
GET    /api/users/{user_id}           — Get user profile
PATCH  /api/users/{user_id}           — Update settings
GET    /api/users/{user_id}/conversations  — List user's conversations
DELETE /api/conversations/{id}        — Delete a conversation
```

### Implementation

- New `src/user_service.py` with CRUD operations
- Update `ConversationManager.create_conversation()` to accept optional `user_id`
- Update `main.py` to resolve user from request context (API key lookup or header)
- Add user routes to `main.py` or a new `src/routes/users.py`

This PR is intentionally minimal — get user identity wired in, defer advanced features.

---

## PR 3: CloudFront Source URLs

**Goal:** Replace expiring presigned S3 URLs with permanent CloudFront URLs for RAG document sources.

**Depends on:** Infra creates CloudFront distribution + OAC (blocked on Adriean)

### CloudFront URL Implementation

Full implementation plan already exists in `docs/components/llm_orchestrator.md` under "Future Enhancement: Permanent Document URLs (CloudFront)". Summary:

1. Add `CLOUDFRONT_BASE_URL` environment variable
2. In `RAGService.__init__`, accept `cloudfront_base_url` parameter
3. Replace `_presign()` with `_document_url()`:

   ```python
   def _document_url(self, s3_uri: str) -> str:
       if not s3_uri or not self._cloudfront_base_url:
           return ""
       key = s3_uri.removeprefix("s3://").partition("/")[2]
       return f"{self._cloudfront_base_url}/{key}"
   ```

4. Remove `s3_client` from `RAGService.__init__` (no longer needed)
5. Update `main.py` lifespan to pass env var
6. Update tests to use the new URL builder

### Fallback Behavior

If `CLOUDFRONT_BASE_URL` is not set, fall back to presigned S3 URLs (current behavior). This way the code change can merge before Infra creates the distribution.

---

## PR 4: Streaming Responses + Tool Activity Indicators

**Goal:** Stream the final response via SSE and send tool activity events so the frontend can show what the model is doing.

### SSE Event Types

```text
event: tool_start
data: {"tool": "search_clinical_documents"}

event: tool_complete
data: {"tool": "search_clinical_documents"}

event: delta
data: {"text": "Based on the clinical guidelines..."}

event: done
data: {"conversation_id": "conv_abc123def456", "sources": [...]}
```

Tool events show only the tool **name** — never inputs or results — to avoid leaking PHI.

### Backend Changes

**`src/services/bedrock_service.py`:**

Add `converse_stream()` method using `client.converse_stream()`. Returns an async generator that yields text chunks. Used only for the final response (after all tools are resolved).

```python
async def converse_stream(
    self, system_prompt: str, messages: list[dict], tool_config: dict | None = None
) -> AsyncGenerator[str, None]:
    """Stream Claude's response text chunk by chunk."""
```

**`src/services/query_router.py`:**

Add `process_stream()` method alongside existing `process()`. The tool-calling loop stays synchronous (Claude needs full tool results before continuing), but:

1. Each tool dispatch yields `tool_start` / `tool_complete` events
2. The final Bedrock call uses `converse_stream()` instead of `converse()`
3. The final text is streamed as `delta` events
4. After streaming completes, yield a `done` event with sources

```python
async def process_stream(self, query: str, history: list[dict]) -> AsyncGenerator[dict, None]:
    """Like process(), but yields SSE event dicts instead of returning QueryResponse."""
```

**`src/main.py`:**

New endpoint or content negotiation on existing endpoint:

```python
from starlette.responses import StreamingResponse

@app.post("/api/query/stream")
async def query_stream_endpoint(request: Request, body: QueryRequest, ...):
    router = request.app.state.query_router
    # ... same validation as query_endpoint ...

    async def event_generator():
        async for event in router.process_stream(body.query, history):
            yield f"event: {event['type']}\ndata: {json.dumps(event['data'])}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
```

### Design Notes

- The non-streaming `POST /api/query` endpoint stays as-is for backward compatibility
- Conversation persistence happens in `done` event handler (same as current `query_endpoint` post-processing)
- If streaming fails mid-response, the client can fall back to the non-streaming endpoint with the same `conversation_id`
- Frontend team (Paul/Hunter) needs to implement `EventSource` client and tool status UI

### Frontend UX (for Paul/Hunter)

During the tool loop, show non-PHI status messages:

- "Searching clinical documents..." (for `search_clinical_documents`)
- "Looking up patient records..." (for any MCP tool)
- "Checking eligibility..." (for `check_presumptive_eligibility`)

Map tool names to friendly display strings in the frontend. The backend only sends the raw tool name.

---

## PR 5: Audit Logging

**Goal:** Append-only audit trail of all requests and responses for healthcare compliance.

**Depends on:** PR 1 (database) ideally, but can be done with structured logging as a first pass

### What to Log

| Field             | Description                                       |
| ----------------- | ------------------------------------------------- |
| `timestamp`       | When the request was received                     |
| `request_id`      | Unique ID per request                             |
| `user_id`         | Who made the request (from PR 2, or API key hash) |
| `conversation_id` | Conversation context                              |
| `query`           | The user's question                               |
| `tools_called`    | List of tool names invoked                        |
| `response_text`   | The assistant's response                          |
| `sources`         | Source citations returned                         |
| `status_code`     | HTTP status of the response                       |
| `latency_ms`      | Total request duration                            |
| `ip_address`      | Client IP                                         |

### Audit Log Storage Options

#### Option A: Database table (recommended if PR 1 is done)

```sql
CREATE TABLE audit_log (
    id              SERIAL PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT now(),
    request_id      TEXT NOT NULL,
    user_id         TEXT,
    conversation_id TEXT,
    query           TEXT NOT NULL,
    tools_called    TEXT[],
    response_text   TEXT,
    sources         JSONB,
    status_code     INTEGER NOT NULL,
    latency_ms      INTEGER,
    ip_address      TEXT
);

-- No foreign keys — audit log must never fail due to referential integrity
-- No UPDATE or DELETE permissions for the application user
```

#### Option B: Structured logging (standalone, no DB dependency)

Emit structured JSON log lines to local stdout first. Route/mirror behavior is controlled by `OBS_LOG_TARGET`:

- `container`: container stdout only
- `cloudwatch` / `container+cloudwatch`: same container stdout plus CloudWatch mirror
- `off`: disable emission

Example payload emission:

```python
logger.info("audit", extra={
    "request_id": request_id,
    "user_id": user_id,
    "query": body.query,
    "tools_called": [...],
    "status_code": 200,
    "latency_ms": elapsed,
})
```

### Audit Implementation

**New file: `src/audit.py`**

- `AuditLogger` class with `log_request()` method
- Accepts the DB engine (Option A) or falls back to structured logging (Option B)
- Called from `main.py` after query processing completes (both success and failure)

**Middleware approach (alternative):**

FastAPI middleware that wraps every `/api/` request, captures timing, and logs on response. Less intrusive than modifying each endpoint.

### Security Requirements

- Audit records are append-only — application DB user should not have UPDATE/DELETE
- PHI in audit logs must be protected with the same access controls as the source data
- Retention policy: configurable, default 90 days (for development)
- In production, consider encrypting audit log contents at rest

---

## PR 6: Knowledge Base Upload Endpoint

**Goal:** Allow users to upload documents to the RAG knowledge base through the API.

### Endpoint

```text
POST /api/documents/upload
Content-Type: multipart/form-data

file: <binary>
metadata: {"title": "Diabetes Protocol", "category": "guidelines"}  (optional JSON)
```

Response:

```json
{
  "document_id": "doc_<uuid>",
  "filename": "diabetes_protocol.pdf",
  "s3_key": "documents/diabetes_protocol.pdf",
  "status": "processing"
}
```

### Endpoint Implementation

**`src/services/document_service.py` (new):**

```python
class DocumentService:
    def __init__(self, s3_client, bucket: str):
        self._s3 = s3_client
        self._bucket = bucket

    async def upload(self, filename: str, content: bytes, metadata: dict) -> dict:
        """Upload a document to S3. The RAG pipeline Lambda handles ingestion."""
```

Steps:

1. Validate file type (PDF, MD, TXT, DOCX — reject executables, images for now)
2. Validate file size (configurable max, e.g. 10MB)
3. Generate a unique S3 key: `documents/<uuid>_<sanitized_filename>`
4. Upload to S3 with metadata tags
5. Return the document ID and S3 key

The RAG pipeline's existing S3 trigger (Lambda) handles chunking, embedding, and ingestion into the Knowledge Base. The orchestrator doesn't need to trigger this explicitly.

### Environment Variables

```bash
RAG_DOCUMENTS_BUCKET=capstone-rag-documents
```

### Access Control

- Same API key auth as other endpoints
- Consider restricting to admin-only if user roles are implemented (PR 2)
- Rate limit: more aggressive than query endpoint (e.g. 5/minute)

### Design Questions

- Should there be a `GET /api/documents` to list uploaded documents?
- Should there be a `DELETE /api/documents/{id}` to remove from KB?
- How long does KB ingestion take? Should we poll for status?

These can be deferred to a follow-up PR.

---

## Implementation Order

| PR                               | Depends On   | Effort | Blocked By                        |
| -------------------------------- | ------------ | ------ | --------------------------------- |
| 1. DB + conversation persistence | Nothing      | Large  | Infra: docker-compose update      |
| 2. User identity + profiles      | PR 1         | Medium | Auth design decision              |
| 3. CloudFront source URLs        | Nothing      | Small  | Infra: CloudFront distribution    |
| 4. Streaming + tool indicators   | Nothing      | Large  | Frontend: EventSource client      |
| 5. Audit logging                 | Ideally PR 1 | Medium | Nothing (can use structured logs) |
| 6. KB upload endpoint            | Nothing      | Medium | RAG pipeline S3 trigger           |

PRs 1, 3, 4, and 6 have no code dependencies on each other and can be developed in parallel on separate branches. PRs 2 and 5 depend on PR 1.

---

## Cross-Team Dependencies

### Infra (Adriean)

- Add orchestrator Postgres container to `docker-compose.yml` (PR 1)
- Create CloudFront distribution + OAC for RAG documents bucket (PR 3)
- Provision RDS for orchestrator in production (PR 1)
- Ensure RAG pipeline S3 trigger is active (PR 6)

### Frontend (Paul/Hunter)

- Implement `EventSource` client for SSE streaming (PR 4)
- Add tool activity status messages in chat UI (PR 4)
- Handle `conversation_id` in error responses (Phase 2 fix)
- Use `title`/`uri`/`url` fields from Source objects in citation rendering

### MCP (Sebastian)

- Seed the MCP database with sample patient data (blocking Phase 2 testing)
