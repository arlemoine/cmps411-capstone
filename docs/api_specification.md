# LLM Orchestrator API Specification

## Overview

The LLM Orchestrator exposes a simple REST API that the Chat UI consumes. It abstracts all complexity of RAG (Bedrock Knowledge Base), MCP (database tools), and AWS Bedrock integration behind a unified interface.

**Scope:**

- Streaming SSE query endpoint (recommended) and legacy blocking endpoint
- Persistent conversation storage (PostgreSQL `user_data` database)
- Simple health check
- Query endpoints with citations
- Auto-generated conversation IDs
- Conversation management (list, rename, delete)

**Design Principles:**

- Frontend sends queries, receives responses - no knowledge of RAG/MCP routing
- Unified response format regardless of data sources used
- Multi-turn conversations via conversation_id
- Simple error messages
- Citations/sources included for transparency with user

**Base URL (Development):** `http://localhost:8080`

---

## Authentication

All API endpoints require a valid Cognito JWT, except for the health check endpoint.

**How to authenticate:**

- Obtain a Cognito access token by authenticating with AWS Cognito
- Include the token as a Bearer header on every request to protected endpoints: `Authorization: Bearer <token>`
- Health check (`/health`) does not require authentication

**Protected endpoints:**

- `POST /api/query/stream` - Requires Bearer JWT (**recommended**)
- `POST /api/query` - Requires Bearer JWT (legacy)
- `GET /api/conversation/{conversation_id}` - Requires Bearer JWT
- `GET /api/conversations` - Requires Bearer JWT
- `PATCH /api/conversation/{conversation_id}` - Requires Bearer JWT
- `DELETE /api/conversation/{conversation_id}` - Requires Bearer JWT
- `GET /api/patients/search` - Requires Bearer JWT

**Error responses:**

- `401 Unauthorized` - Missing, invalid, or expired token

**Identity resolution:**
The orchestrator verifies the JWT signature against Cognito's JWKS endpoint, extracts the `sub` claim, and resolves the internal user ID via the `user_identities` table in the `user_data` database. User identity is never accepted from request body or query parameters.

**Note:** The previous API key (`X-API-Key` / `API_KEY` env var) and `DEV_MODE` bypass have been removed. Local development requires a real token from the dev Cognito pool. See `docs/AUTHENTICATION_SETUP.md` for test user credentials and token acquisition.

---

## CORS (Cross-Origin Resource Sharing)

The API is configured to accept requests from the frontend application, which runs on a different origin (port) during development.

**Why CORS is needed:**

The frontend (React) and backend (FastAPI) run on different ports, which browsers treat as different origins. Without CORS configuration, browsers block these cross-origin requests for security reasons.

**CORS Settings:**

- **Allowed Origins**: Frontend URLs (e.g., `http://localhost:3000`, `http://localhost:5173`)
- **Allowed Methods**: `GET`, `POST`, `PATCH`, `DELETE`, `OPTIONS`
- **Allowed Headers**: `Content-Type`, `Authorization`, `X-Request-ID`, `X-Trace-ID`
- **Allow Credentials**: `false`
- **Max Age**: 600 seconds (cache preflight requests for 10 minutes)

**Development vs Production:**

- **Development**: Allow `http://localhost:3000` and `http://localhost:5173` (Vite default)
- **Production**: Allow only the deployed frontend domain via `FRONTEND_URL` environment variable

**Preflight Requests:**

Browsers automatically send OPTIONS requests before POST/DELETE requests with custom headers. The API responds with appropriate CORS headers to allow these requests.

---

## Endpoints

### Quick Reference

| # | Method | Path | Auth | Rate Limit | Purpose |
|---|--------|------|------|------------|---------|
| 1 | GET | /health | No | — | Health check |
| 2 | POST | /api/query/stream | Yes | 20/min | **Recommended**: streaming SSE query |
| 3 | POST | /api/query | Yes | 20/min | Legacy: blocking JSON query |
| 4 | GET | /api/conversation/{id} | Yes | 100/min | Get conversation history |
| 5 | GET | /api/conversations | Yes | 100/min | List all user conversations |
| 6 | PATCH | /api/conversation/{id} | Yes | 100/min | Rename a conversation |
| 7 | DELETE | /api/conversation/{id} | Yes | 100/min | Delete a conversation |
| 8 | GET | /api/patients/search | Yes | — | Search patients by name or MRN |

---

### 1. Health Check

**Purpose:** Verify service is running

**Authentication:** Not required (public endpoint)

```http
GET /health
```

**Response:**

```json
{
  "status": "healthy",
  "version": "0.1.0",
  "timestamp": "2024-02-17T10:30:00Z"
}
```

**Status Codes:**

- `200 OK` - Service is healthy
- `503 Service Unavailable` - Service is down

---

### 2. Stream Query (Recommended)

> **New frontend integrations must use this endpoint.** The blocking `/api/query` endpoint is retained for backward compatibility only. Streaming delivers the first visible response token 10–30 seconds earlier (measured: TTFP ~1.6–1.9s streaming vs 16–36s blocking).

**Purpose:** Submit a user query and receive an AI-generated response as a stream of Server-Sent Events

**Authentication:** Required

```http
POST /api/query/stream
```

**Request Headers:**

```text
Authorization: Bearer <token>
Content-Type: application/json
```

**Request Body:**

```json
{
  "query": "What is patient 12345's current blood pressure?",
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
}
```

Field details are identical to `POST /api/query` — see §3 below.

**Response:**

`200 OK` with headers:
```text
Content-Type: text/event-stream
Cache-Control: no-cache
X-Accel-Buffering: no
```

**SSE Wire Format:**

Each event is two lines followed by a blank line:

```text
event: <type>
data: <json>

```

**SSE Event Reference:**

| Event | Data fields | When emitted |
|-------|-------------|--------------|
| `text_delta` | `text: string` | Per LLM token — preamble before tool calls and the final answer |
| `tool_start` | `tool: string`, `tool_use_id: string`, `iteration: number` | Before each tool call dispatches |
| `tool_done` | `tool: string`, `tool_use_id: string`, `elapsed_ms: number`, `iteration: number` | After each tool call completes |
| `sources` | `sources: Source[]` | Once, after the final answer is assembled |
| `title` | `conversation_id: string`, `title: string` | First exchange only, after `sources`, before `done`. Omitted if title service is unconfigured or DB write fails |
| `done` | `conversation_id: string`, `message_saved: boolean` | Last event on success; conversation is persisted before this fires |
| `error` | `error: string`, `error_class: string`, `conversation_id: string` | On exception; stream ends after this event |

`error_class` values: `BedrockServiceError`, `MCPServiceError`, `RAGServiceError`, `QueryRouterError`, `InternalError`

**Notes on event ordering:**

- `tool_start` / `tool_done` pairs repeat for each tool call iteration
- Multiple `tool_start` events may fire before their corresponding `tool_done` events (tools are dispatched in parallel within an iteration)
- `sources` always precedes `done`
- `title` fires after `sources` and before `done`, only on the first exchange of a new conversation. May be absent if the title service is unconfigured or the DB write fails — clients must not depend on its presence. When present, the DB has already been updated; a subsequent `GET /api/conversations` will reflect the title
- After an `error` event no further events follow

**Error Handling:**

- **Pre-stream errors** (before any bytes are sent): standard HTTP JSON response — `401`, `404`, `422`, `503`
- **In-stream errors**: `error` SSE event is emitted; the stream terminates; conversation is not persisted

**Status Codes:**

- `200 OK` — Stream started successfully (errors during streaming are sent as `error` SSE events)
- `400 Bad Request` — Invalid request format. Response: `{"error": "..."}`
- `401 Unauthorized` — Missing, invalid, or expired token. Response: `{"error": "..."}`
- `404 Not Found` — `conversation_id` not found or not owned. Response: `{"error": "..."}`
- `422 Unprocessable Entity` — Validation failure (empty query, invalid UUID). Response: `{"error": "..."}`
- `429 Too Many Requests` — Rate limit exceeded
- `503 Service Unavailable` — Service not configured. Response: `{"error": "..."}`

**curl Example:**

```bash
curl -N -X POST http://localhost:8080/api/query/stream \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "Introduce yourself in one sentence."}'
```

**TypeScript Client Example:**

```typescript
async function* streamQuery(query: string, token: string, conversationId?: string) {
  const res = await fetch(`${API_BASE_URL}/api/query/stream`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ query, conversation_id: conversationId }),
  });

  if (!res.ok) {
    const errorData = await res.json();
    throw new QueryError(errorData.error, res.status, errorData.conversation_id);
  }

  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split('\n\n');
    buf = parts.pop()!;
    for (const part of parts) {
      const eventLine = part.match(/^event: (.+)$/m)?.[1];
      const dataLine = part.match(/^data: (.+)$/m)?.[1];
      if (eventLine && dataLine) {
        yield { type: eventLine, data: JSON.parse(dataLine) } as StreamEvent;
      }
    }
  }
}
```

---

### 3. Send Query (Legacy)

> **Legacy endpoint — use `/api/query/stream` for new integrations.** This endpoint blocks until the full response is assembled (typically 16–36 seconds). It is retained for backward compatibility.
>
> **No title generation.** Conversation titles are not generated when using this endpoint. Because this endpoint is being phased out, title generation will not be added to it. Conversations started via this endpoint will have a `null` title in `GET /api/conversations` unless manually set via `PATCH /api/conversation/{id}`.

**Purpose:** Submit a user query and receive AI-generated response as a single JSON object

**Authentication:** Required

```http
POST /api/query
```

**Request Headers:**

```text
Authorization: Bearer <token>
Content-Type: application/json
```

**Request Body:**

```json
{
  "query": "What is patient 12345's current blood pressure?",
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"  // Optional - auto-generated if omitted
}
```

**Field Details:**

- `query` (required): The user's question or prompt
- `conversation_id` (optional): ID for multi-turn conversations. If omitted, a new ID is generated and returned. Generating a new conversation ID indicates the start of a new conversation. Subsequent queries with the same conversation ID will maintain context.

**Response (RAG Only):**

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "response": "According to current clinical guidelines, a blood pressure reading below 120/80 mmHg is considered normal for adults [1].",
  "sources": [
    {
      "citation": "[1]",
      "type": "rag",
      "title": "Clinical Guidelines For Hypertension Management 2024",
      "url": "https://presigned-s3-url...",
      "metadata": {}
    }
  ]
}
```

**Response (MCP Only):**

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "response": "Patient 12345's most recent blood pressure reading was 120/80 mmHg, recorded on January 15, 2024 [1].",
  "sources": [
    {
      "citation": "[1]",
      "type": "mcp",
      "title": "get_patient_full_info",
      "url": "",
      "metadata": {
        "input": {"patient_id": "12345"},
        "record_count": 1
      }
    }
  ]
}
```

**Response (RAG + MCP):**

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "response": "Patient 12345's most recent blood pressure reading was 120/80 mmHg [1]. According to current clinical guidelines, this is within the normal range for adults [2].",
  "sources": [
    {
      "citation": "[1]",
      "type": "mcp",
      "title": "get_patient_full_info",
      "url": "",
      "metadata": {
        "input": {"patient_id": "83756"},
        "record_count": 1
      }
    },
    {
      "citation": "[2]",
      "type": "rag",
      "title": "Clinical Guidelines For Hypertension Management 2024",
      "url": "https://presigned-s3-url...",
      "metadata": {}
    }
  ]
}
```

**Response (No Results Found):**

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "response": "I couldn't find specific information about that. Could you please rephrase your question or provide more details?",
  "sources": []
}
```

**Error Responses:**

Validation and auth errors return a simple error object:

```json
{
  "error": "Query text cannot be empty"
}
```

Upstream failures (500, 502) include `conversation_id` so the client can retry on the same conversation:

```json
{
  "error": "Upstream AI service error",
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
}
```

This is important for mid-conversation errors — the client should preserve the `conversation_id` and allow the user to retry their query without losing the conversation.

**Status Codes:**

- `200 OK` - Query processed successfully
- `400 Bad Request` - Invalid request (empty query, invalid format). Response: `{"error": "..."}`
- `401 Unauthorized` - Missing, invalid, or expired token. Response: `{"error": "..."}`
- `429 Too Many Requests` - Rate limit exceeded
- `500 Internal Server Error` - Server error. Response: `{"error": "...", "conversation_id": "..."}`
- `502 Bad Gateway` - Upstream service (Bedrock/MCP) error. Response: `{"error": "...", "conversation_id": "..."}`
- `503 Service Unavailable` - Service not configured. Response: `{"error": "..."}`

---

### 4. Get Conversation History

**Purpose:** Retrieve conversation history for a specific conversation ID

**Authentication:** Required

```http
GET /api/conversation/{conversation_id}
```

**Request Headers:**

```http
Authorization: Bearer <token>
```

**Path Parameters:**

- `conversation_id` (required): The conversation to retrieve

**Response (Success):**

```json
{
  "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "messages": [
    {
      "role": "user",
      "content": "What is patient 12345's blood pressure?"
    },
    {
      "role": "assistant",
      "content": "Patient 12345's most recent blood pressure reading was 120/80 mmHg [1].",
      "sources": [
        {
          "citation": "[1]",
          "type": "rag",
          "title": "Hypertension Management Protocol",
          "url": "https://presigned-s3-url..."
        }
      ]
    },
    {
      "role": "user",
      "content": "What about cholesterol?"
    },
    {
      "role": "assistant",
      "content": "Patient 12345's cholesterol is 180 mg/dL [1].",
      "sources": [
        {
          "citation": "[1]",
          "type": "rag",
          "title": "Lipid Management Guidelines",
          "url": "https://presigned-s3-url..."
        }
      ]
    }
  ],
  "message_count": 4
}
```

**Error Response:**

```json
{
  "error": "Conversation not found"
}
```

**Status Codes:**

- `200 OK` - Conversation found
- `400 Bad Request` - Invalid conversation_id format
- `401 Unauthorized` - Missing, invalid, or expired token
- `404 Not Found` - Conversation doesn't exist or expired
- `429 Too Many Requests` - Rate limit exceeded

---

### 5. List Conversations

**Purpose:** List all conversations owned by the authenticated user

**Authentication:** Required

```http
GET /api/conversations
```

**Request Headers:**

```http
Authorization: Bearer <token>
```

**Response (Success):**

```json
{
  "conversations": [
    {
      "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "title": "Patient 12345 Blood Pressure Discussion",
      "created_at": "2026-03-15T10:00:00Z",
      "updated_at": "2026-03-15T10:05:00Z",
      "message_count": 4,
      "first_user_message": "What is patient 12345's current blood pressure?"
    },
    {
      "conversation_id": "1a2b3c4d-5e6f-7890-abcd-ef1234567890",
      "title": null,
      "created_at": "2026-03-14T09:00:00Z",
      "updated_at": "2026-03-14T09:00:00Z",
      "message_count": 2,
      "first_user_message": null
    }
  ],
  "count": 2
}
```

**Notes:**

- Sorted by `updated_at` descending (most recently active first)
- Returns an empty list (`"conversations": [], "count": 0`) if the user has no conversations — never 404
- `title` is populated automatically after the first exchange via the streaming SSE flow. Conversations created before title generation was deployed will have `title: null` permanently (no backfill) — render a fallback using `first_user_message`
- `first_user_message` is the content of the first user message in the conversation; use it as a sidebar fallback label when `title` is `null`
- `updated_at` advances only when a message is written, not on reads
- No pagination — all conversations are returned in a single response. This is intentional for the current scope; future versions may add `limit`/`offset` query parameters
- Not intended for frequent polling; call on mount and after conversation creation

**Status Codes:**

- `200 OK` - Always returned for an authenticated request (empty list if no conversations)
- `401 Unauthorized` - Missing, invalid, or expired token
- `429 Too Many Requests` - Rate limit exceeded

---

### 6. Rename Conversation

**Purpose:** Update the display title of a conversation

**Authentication:** Required

```http
PATCH /api/conversation/{conversation_id}
```

**Request Headers:**

```http
Authorization: Bearer <token>
Content-Type: application/json
```

**Path Parameters:**

- `conversation_id` (required): The UUID of the conversation to rename

**Request Body:**

```json
{
  "title": "Patient 12345 — Blood Pressure Discussion"
}
```

**Field Details:**

- `title` (required): New display title, 1–200 characters

**Response (Success):**

```text
204 No Content
(empty body)
```

**Error Responses:**

```json
{
  "error": "Conversation not found"
}
```

**Status Codes:**

- `204 No Content` - Title updated successfully
- `400 Bad Request` - Invalid `conversation_id` format (not a UUID)
- `401 Unauthorized` - Missing, invalid, or expired token
- `404 Not Found` - Conversation does not exist or is not owned by the authenticated user
- `422 Unprocessable Entity` - `title` is empty, exceeds 200 characters, or field is missing
- `429 Too Many Requests` - Rate limit exceeded

**Notes:**

- Non-enumerating: `404` is returned for both missing and cross-user conversations
- All error responses use `{"error": "..."}` shape

**TypeScript Example:**

```typescript
export async function renameConversation(
  conversationId: string,
  title: string,
  token: string,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/conversation/${conversationId}`, {
    method: 'PATCH',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ title }),
  });

  if (!response.ok) {
    const errorData: ErrorResponse = await response.json();
    throw new Error(errorData.error);
  }
}
```

---

### 7. Delete Conversation

**Purpose:** Permanently delete a specific conversation and all its messages

**Authentication:** Required

```http
DELETE /api/conversation/{conversation_id}
```

**Request Headers:**

```http
Authorization: Bearer <token>
```

**Path Parameters:**

- `conversation_id` (required): The UUID of the conversation to delete

**Response (Success):**

```text
204 No Content
(empty body)
```

**Error Response:**

```json
{
  "error": "Conversation not found"
}
```

**Status Codes:**

- `204 No Content` - Conversation deleted successfully
- `400 Bad Request` - Invalid `conversation_id` format (not a UUID)
- `401 Unauthorized` - Missing, invalid, or expired token
- `404 Not Found` - Conversation does not exist or is not owned by the authenticated user
- `429 Too Many Requests` - Rate limit exceeded

**Notes:**

- Deletion cascades to all messages and bookmarks associated with the conversation
- A second `DELETE` on the same `conversation_id` returns `404` — the operation is not idempotent once the resource is gone
- Non-enumerating: `404` is returned for both missing and cross-user conversations; clients cannot distinguish the two cases
- All error responses use `{"error": "..."}` — not FastAPI's default `{"detail": "..."}` shape

---

### 8. Patient Search

**Purpose:** Search patients by name or MRN. Results are used to populate the patient selector in the Chat UI before starting a query.

**Authentication:** Required

```http
GET /api/patients/search?q={search_term}&limit={limit}
```

**Query Parameters:**

- `q` (required): Search string — matches against patient name and MRN. Must be non-empty.
- `limit` (optional, default `20`, max `50`): Maximum number of results to return.

**Request Headers:**

```http
Authorization: Bearer <token>
```

**Response (Success):**

```json
[
  {
    "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
    "mrn": "MRN-001234",
    "first_name": "Jane",
    "last_name": "Doe",
    "date_of_birth": "1980-04-15",
    "age": 46,
    "gender": "Female",
    "phone": "555-867-5309",
    "address_city": "Springfield",
    "address_state": "IL"
  }
]
```

**Field Details:**

- `gender`, `phone`, `address_city`, `address_state` — optional; may be `null`
- Returns an empty array `[]` when no patients match — never 404

**Status Codes:**

- `200 OK` — Results returned (empty array if no matches)
- `400 Bad Request` — `q` is missing or empty. Response: `{"error": "Search query is required"}`
- `401 Unauthorized` — Missing, invalid, or expired token
- `502 Bad Gateway` — MCP server (patient data service) unreachable or returned an error

**Notes:**

- Proxies to the MCP server's `search_patients` tool; the orchestrator does not query the patient database directly
- `limit` is capped server-side at 50 regardless of the value sent by the client
- No rate limit is applied to this endpoint

**curl Example:**

```bash
curl "http://localhost:8080/api/patients/search?q=Doe&limit=10" \
  -H "Authorization: Bearer $TOKEN"
```

**TypeScript Example:**

```typescript
export interface PatientSearchResult {
  id: string;
  mrn: string;
  first_name: string;
  last_name: string;
  date_of_birth: string;       // YYYY-MM-DD
  age: number;
  gender: string | null;
  phone: string | null;
  address_city: string | null;
  address_state: string | null;
}

export async function searchPatients(
  q: string,
  token: string,
  limit = 20,
): Promise<PatientSearchResult[]> {
  const url = new URL(`${API_BASE_URL}/api/patients/search`);
  url.searchParams.set('q', q);
  url.searchParams.set('limit', String(limit));

  const response = await fetch(url.toString(), {
    headers: { 'Authorization': `Bearer ${token}` },
  });

  if (!response.ok) {
    const err: ErrorResponse = await response.json();
    throw new Error(err.error);
  }
  return response.json();
}
```

---

## Request/Response Flow

### Streaming Query Flow (Recommended)

```text
1. Frontend → POST /api/query/stream
   { "query": "Does patient 123 meet diabetes protocol criteria?" }

2. Orchestrator begins streaming immediately:
   event: text_delta      data: {"text": "Let me check "}
   event: tool_start      data: {"tool": "get_patient_full_info", "tool_use_id": "toolu_01", "iteration": 1}
   event: tool_done       data: {"tool": "get_patient_full_info", "elapsed_ms": 312.4, "iteration": 1}
   event: text_delta      data: {"text": "Yes, patient 123 meets the criteria [1][2]..."}
   event: sources         data: {"sources": [...]}
   event: title           data: {"conversation_id": "3fa85f64-...", "title": "Patient 123 Diabetes Criteria"}
   event: done            data: {"conversation_id": "3fa85f64-...", "message_saved": true}
```

### Legacy Blocking Query Flow

```text
1. Frontend → POST /api/query
   { "query": "Does patient 123 meet diabetes protocol criteria?" }

2. Orchestrator: routes query through available tools (RAG + MCP), assembles results,
   calls Bedrock to generate a cited response (blocks 16–36 seconds)

3. Orchestrator → Frontend (single JSON response)
   {
     "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
     "response": "Yes, patient 123 meets the criteria [1][2]...",
     "sources": [...]
   }
```

---

## Frontend Integration

### TypeScript API Client

```typescript
// src/api/orchestrator.ts
// Token acquisition: see docs/AUTHENTICATION_SETUP.md for how to obtain a
// Cognito access token (fetchAuthSession from aws-amplify/auth).

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8080';

// ── Shared types ──────────────────────────────────────────────────────────────

export interface QueryRequest {
  query: string;
  conversation_id?: string;
}

export interface Source {
  citation: string;
  type: 'rag' | 'mcp';
  title: string;
  url: string;
  metadata: Record<string, unknown>;
}

export interface Message {
  role: 'user' | 'assistant';
  content: string;
  sources?: Source[];
}

export interface ErrorResponse {
  error: string;
}

export class QueryError extends Error {
  conversation_id?: string;
  status: number;

  constructor(message: string, status: number, conversationId?: string) {
    super(message);
    this.status = status;
    this.conversation_id = conversationId;
  }
}

// ── Streaming types ───────────────────────────────────────────────────────────

export type StreamEvent =
  | { type: 'text_delta'; data: { text: string } }
  | { type: 'tool_start'; data: { tool: string; tool_use_id: string; iteration: number } }
  | { type: 'tool_done'; data: { tool: string; tool_use_id: string; elapsed_ms: number; iteration: number } }
  | { type: 'sources'; data: { sources: Source[] } }
  | { type: 'title'; data: { conversation_id: string; title: string } }
  | { type: 'done'; data: { conversation_id: string; message_saved: boolean } }
  | { type: 'error'; data: { error: string; error_class: string; conversation_id: string } };

// ── Conversation types ────────────────────────────────────────────────────────

export interface QueryResponse {
  conversation_id: string;
  response: string;
  sources: Source[];
}

export interface ConversationHistoryResponse {
  conversation_id: string;
  messages: Message[];
  message_count: number;
}

export interface ConversationSummary {
  conversation_id: string;
  title: string | null;               // null for conversations pre-dating title generation; render first_user_message as fallback
  created_at: string;                 // ISO 8601 with Z
  updated_at: string;                 // ISO 8601 with Z
  message_count: number;
  first_user_message: string | null;  // content of the first user message; use as sidebar fallback when title is null
}

export interface ConversationListResponse {
  conversations: ConversationSummary[];
  count: number;
}

export interface RenameConversationRequest {
  title: string;  // 1–200 characters
}

// ── Functions ─────────────────────────────────────────────────────────────────

export async function checkHealth() {
  const response = await fetch(`${API_BASE_URL}/health`);
  return response.json();
}

/**
 * Stream a query via SSE. Yields StreamEvent objects as they arrive.
 * Use this for all new frontend integrations — see endpoint §2 for event reference.
 */
export async function* streamQuery(
  request: QueryRequest,
  token: string,
): AsyncGenerator<StreamEvent> {
  const res = await fetch(`${API_BASE_URL}/api/query/stream`, {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(request),
  });

  if (!res.ok) {
    const errorData = await res.json();
    throw new QueryError(errorData.error, res.status, errorData.conversation_id);
  }

  const reader = res.body!.getReader();
  const dec = new TextDecoder();
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split('\n\n');
    buf = parts.pop()!;
    for (const part of parts) {
      const eventLine = part.match(/^event: (.+)$/m)?.[1];
      const dataLine = part.match(/^data: (.+)$/m)?.[1];
      if (eventLine && dataLine) {
        yield { type: eventLine, data: JSON.parse(dataLine) } as StreamEvent;
      }
    }
  }
}

/** Legacy blocking query — prefer streamQuery for new work. */
export async function sendQuery(request: QueryRequest, token: string): Promise<QueryResponse> {
  const response = await fetch(`${API_BASE_URL}/api/query`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new QueryError(errorData.error, response.status, errorData.conversation_id);
  }

  return response.json();
}

export async function getConversation(
  conversationId: string,
  token: string,
): Promise<ConversationHistoryResponse> {
  const response = await fetch(
    `${API_BASE_URL}/api/conversation/${conversationId}`,
    { headers: { 'Authorization': `Bearer ${token}` } },
  );

  if (!response.ok) {
    const errorData: ErrorResponse = await response.json();
    throw new QueryError(errorData.error, response.status);
  }

  return response.json();
}

export async function getConversations(token: string): Promise<ConversationListResponse> {
  const response = await fetch(`${API_BASE_URL}/api/conversations`, {
    headers: { 'Authorization': `Bearer ${token}` },
  });

  if (!response.ok) {
    const errorData: ErrorResponse = await response.json();
    throw new QueryError(errorData.error, response.status);
  }

  return response.json();
}

export async function renameConversation(
  conversationId: string,
  title: string,
  token: string,
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/conversation/${conversationId}`, {
    method: 'PATCH',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ title } satisfies RenameConversationRequest),
  });

  if (!response.ok) {
    const errorData: ErrorResponse = await response.json();
    throw new QueryError(errorData.error, response.status);
  }
}

export async function deleteConversation(conversationId: string, token: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/conversation/${conversationId}`, {
    method: 'DELETE',
    headers: { 'Authorization': `Bearer ${token}` },
  });

  if (!response.ok) {
    const errorData: ErrorResponse = await response.json();
    throw new QueryError(errorData.error, response.status);
  }
}
```

---

## Developer Reference

For implementation details — service architecture, code conventions, and how to develop the orchestrator — see [`llm-orchestrator/README.md`](../llm-orchestrator/README.md).

---

## Configuration

### Environment Variables

```bash
# .env file
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=<bedrock-model-id>
BEDROCK_KB_ID=<knowledge-base-id>
MCP_SERVER_URL=http://mcp-server:8000
COGNITO_REGION=us-east-1
COGNITO_USER_POOL_ID=<your-pool-id>
COGNITO_CLIENT_ID=<your-client-id>
FRONTEND_URL=https://your-app.com    # Optional: Production frontend origin for CORS
```

**Authentication Configuration:**

- All three Cognito variables are required — the server will refuse to start if any are missing
- Local development requires a real Cognito access token; see `docs/AUTHENTICATION_SETUP.md` for token acquisition
- There is no bypass mode — every request to a protected endpoint must carry a valid Bearer token

**CORS Configuration:**

- `FRONTEND_URL` is optional for development (common ports already allowed: 3000, 5173, 4173)
- For production, set `FRONTEND_URL` to your deployed frontend domain (e.g., `https://your-app.com`)
- Never use wildcards (`*`) for allowed origins with authentication

---

## Testing

### Example Queries

```bash
# Obtain a token first — see docs/AUTHENTICATION_SETUP.md for full instructions.
# Quick CLI method (requires AWS credentials and ADMIN_NO_SRP_AUTH enabled):
# TOKEN=$(aws cognito-idp admin-initiate-auth ... | jq -r '.AuthenticationResult.AccessToken')

# Test 1: Health check (no token required)
curl http://localhost:8080/health

# Test 2: Streaming query (recommended) — -N disables output buffering
curl -N -X POST http://localhost:8080/api/query/stream \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": "What is diabetes?"}'

# Test 3: Follow-up streaming query (with conversation_id)
curl -N -X POST http://localhost:8080/api/query/stream \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": "What are the symptoms?", "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"}'

# Test 4: Legacy blocking query (use streaming above for new work)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": "What is patient 12345'\''s blood pressure?"}'

# Test 5: Invalid query (empty)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": ""}'

# Test 6: Get conversation history
curl http://localhost:8080/api/conversation/3fa85f64-5717-4562-b3fc-2c963f66afa6 \
  -H "Authorization: Bearer $TOKEN"

# Test 7: List conversations
curl http://localhost:8080/api/conversations \
  -H "Authorization: Bearer $TOKEN"

# Expected: 200 with conversations array (empty if no prior queries)

# Test 7b: Get non-existent conversation (should return 404)
curl http://localhost:8080/api/conversation/invalid_id \
  -H "Authorization: Bearer $TOKEN"

# Test 7c: Rename a conversation
curl -X PATCH http://localhost:8080/api/conversation/3fa85f64-5717-4562-b3fc-2c963f66afa6 \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title": "Patient 12345 BP Discussion"}' \
  -i

# Expected: HTTP/1.1 204 No Content, empty body

# Test 7d: Delete a conversation (replace UUID with a real conversation_id)
curl -X DELETE http://localhost:8080/api/conversation/3fa85f64-5717-4562-b3fc-2c963f66afa6 \
  -H "Authorization: Bearer $TOKEN" \
  -i

# Expected: HTTP/1.1 204 No Content, empty body

# Test 7e: Second delete on same ID (should return 404)
curl -X DELETE http://localhost:8080/api/conversation/3fa85f64-5717-4562-b3fc-2c963f66afa6 \
  -H "Authorization: Bearer $TOKEN"

# Expected: 404  {"error": "Conversation not found"}

# Test 8: Query without token (should return 401)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is diabetes?"}'

# Test 9: Query with invalid token (should return 401)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer invalid-token" \
  -d '{"query": "What is diabetes?"}'

# Test 10: CORS preflight request (should return CORS headers)
curl -X OPTIONS http://localhost:8080/api/query \
  -H "Origin: http://localhost:3000" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: Content-Type, Authorization" \
  -v

# Expected response headers:
# Access-Control-Allow-Origin: http://localhost:3000
# Access-Control-Allow-Methods: GET, POST, PATCH, DELETE, OPTIONS
# Access-Control-Allow-Headers: Content-Type, Authorization, X-Request-ID, X-Trace-ID

# Test 11: Rate limiting (send 21 requests rapidly, 21st should return 429)
for i in {1..21}; do
  curl -X POST http://localhost:8080/api/query \
    -H "Content-Type: application/json" \
    -H "Authorization: Bearer $TOKEN" \
    -d '{"query": "Test rate limit"}' \
    -w "\nRequest $i: HTTP %{http_code}\n"
done

# Expected: First 20 requests return 200, 21st returns 429
```

---

## Upcoming Work

Planned additions tracked in [`docs/plans/orchestrator_pr_plans.md`](plans/orchestrator_pr_plans.md):

- **Pagination** — `GET /api/conversations` currently returns all conversations; `limit`/`offset` parameters planned
- **Audit logging** — patient data access logging for HIPAA compliance
- **Knowledge base upload endpoint** — document ingestion via API

---

## Notes

- **Conversation storage**: PostgreSQL (`user_data` database). Conversations persist across container restarts. Conversations inactive for more than `CONV_RETENTION_DAYS` days (default: 30) are automatically removed.
- **Rate limiting**: Keyed by JWT `sub` claim. `POST /api/query/stream` and `POST /api/query` share one bucket of 20 requests per minute (Bedrock calls are expensive). Conversation management endpoints (`GET /api/conversation/{id}`, `GET /api/conversations`, `PATCH /api/conversation/{id}`, `DELETE /api/conversation/{id}`) are limited to 100 requests per minute. Each bucket is independent — conversation calls do not count against the query limit. Rate limit state resets on container restart. Returns `429 Too Many Requests` when exceeded.
- **Error logging**: All errors should be logged internally but return simple error messages to frontend
- **Citations**: The orchestrator is responsible for parsing citation markers `[1]`, `[2]` from Claude's response and matching them to sources
- **New chat**: Frontend generates a new conversation by omitting `conversation_id` in next query

---

## Common Issues

### CORS Errors

**Symptom:** Browser console shows errors like `"CORS policy: No 'Access-Control-Allow-Origin' header is present"`

**Common causes:**

1. Frontend origin not in the server's `allow_origins` list
2. `Authorization` header not in `allow_headers`
3. Typo in origin URL (check trailing slashes)

**Diagnosis:**

Check the browser Network tab for the preflight OPTIONS request and verify the response includes:

- `Access-Control-Allow-Origin: http://localhost:5173` (or your origin)
- `Access-Control-Allow-Headers: Content-Type, Authorization, X-Request-ID, X-Trace-ID`

Test preflight manually:

```bash
curl -X OPTIONS http://localhost:8080/api/query \
  -H "Origin: http://localhost:5173" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: Content-Type, Authorization" \
  -v
```

**Common causes from the frontend side:**

- Origin URL doesn't match what's in the server's allow-list (check `VITE_API_URL`, no trailing slashes)
- Missing `Authorization` header in request
- Production deploy: `FRONTEND_URL` env var not set on the server to match your deployed domain

---

## Security Considerations

**JWT Bearer Authentication (Cognito RS256):**

- Every protected request must carry a valid Cognito access token in the `Authorization: Bearer` header
- Tokens are verified against Cognito's public JWKS endpoint (RS256 signature + issuer + `token_use` claim)
- Tokens expire after 1 hour; clients must refresh via Cognito before expiry
- There is no bypass mode — `DEV_MODE` has been removed

**Best Practices:**

- Never commit tokens or credentials to git
- Store Cognito config in environment variables (Pool ID, Client ID)
- Use separate Cognito user pools or app clients for dev/staging/production

**HTTPS/TLS:**

TLS is enforced at the infrastructure level (AWS ALB), not in the application code. The container runs HTTP internally — this is the standard AWS/Fargate pattern. In production, the ALB listener is configured for HTTPS and forwards traffic to the container over HTTP on the internal network. Never expose the container port directly to the internet without TLS at the edge.

**CORS Security:**

- Only allow specific trusted origins (never use wildcard `*`)
- Use explicit origin list for development (localhost ports)
- Set `FRONTEND_URL` environment variable for production origin
- Different allowed origins for dev vs production environments

**Production requirements:** HTTPS/TLS for all API traffic (mandatory for PHI), audit logging of patient data access, secure credential storage (AWS Secrets Manager), HIPAA compliance.

Role-based access control (RBAC) and per-user conversation persistence are tracked in the longer-term backlog.
