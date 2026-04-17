# LLM Orchestrator API Specification

## Overview

The LLM Orchestrator exposes a simple REST API that the Chat UI consumes. It abstracts all complexity of RAG (Bedrock Knowledge Base), MCP (database tools), and AWS Bedrock integration behind a unified interface.

**Scope:**

- Non-streaming request/response
- Persistent conversation storage (PostgreSQL `user_data` database)
- Simple health check
- Query endpoint with citations
- Auto-generated conversation IDs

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

- `POST /api/query` - Requires Bearer JWT
- `GET /api/conversation/{conversation_id}` - Requires Bearer JWT
- `GET /api/conversations` - Requires Bearer JWT
- `DELETE /api/conversation/{conversation_id}` - Requires Bearer JWT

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
- **Allowed Methods**: `GET`, `POST`, `DELETE`, `OPTIONS`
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

### 2. Send Query

**Purpose:** Submit a user query and receive AI-generated response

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

### 3. Get Conversation History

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

### 4. List Conversations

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
      "title": null,
      "created_at": "2026-03-15T10:00:00Z",
      "updated_at": "2026-03-15T10:05:00Z",
      "message_count": 4
    },
    {
      "conversation_id": "1a2b3c4d-5e6f-7890-abcd-ef1234567890",
      "title": null,
      "created_at": "2026-03-14T09:00:00Z",
      "updated_at": "2026-03-14T09:00:00Z",
      "message_count": 2
    }
  ],
  "count": 2
}
```

**Notes:**

- Sorted by `updated_at` descending (most recently active first)
- Returns an empty list (`"conversations": [], "count": 0`) if the user has no conversations — never 404
- `title` is always present in the response but currently always `null` — clients should render a fallback (e.g., first user message content)
- `updated_at` advances only when a message is written, not on reads
- No pagination — all conversations are returned in a single response. This is intentional for the current scope; future versions may add `limit`/`offset` query parameters
- Not intended for frequent polling; call on mount and after conversation creation

**Status Codes:**

- `200 OK` - Always returned for an authenticated request (empty list if no conversations)
- `401 Unauthorized` - Missing, invalid, or expired token
- `429 Too Many Requests` - Rate limit exceeded

---

### 5. Delete Conversation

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

## Request/Response Flow

### Typical Query Flow

```text
1. Frontend → POST /api/query
   {
     "query": "Does patient 123 meet diabetes protocol criteria?"
   }

2. Orchestrator: routes query through available tools (RAG document search and/or MCP patient data), assembles results, and calls Bedrock to generate a cited response

3. Orchestrator → Frontend Response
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

export interface QueryResponse {
  conversation_id: string;
  response: string;
  sources: Source[];
}

export interface ErrorResponse {
  error: string;
}

export interface QueryErrorResponse {
  error: string;
  conversation_id: string;
}

export interface Message {
  role: 'user' | 'assistant';
  content: string;
  sources?: Source[];
}

export interface ConversationHistoryResponse {
  conversation_id: string;
  messages: Message[];
  message_count: number;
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
    // 500/502 errors include conversation_id so the user can retry
    throw new QueryError(
      errorData.error,
      response.status,
      errorData.conversation_id,
    );
  }

  return response.json();
}

export async function checkHealth() {
  const response = await fetch(`${API_BASE_URL}/health`);
  return response.json();
}

export async function getConversation(
  conversationId: string,
  token: string,
): Promise<ConversationHistoryResponse> {
  const response = await fetch(
    `${API_BASE_URL}/api/conversation/${conversationId}`,
    {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    }
  );

  if (!response.ok) {
    if (response.status === 401) {
      throw new Error('Unauthorized: invalid or expired token');
    }
    if (response.status === 404) {
      throw new Error('Conversation not found');
    }
    const errorData: ErrorResponse = await response.json();
    throw new Error(errorData.error);
  }

  return response.json();
}

export interface ConversationSummary {
  conversation_id: string;
  title: string | null;  // always present, may be null — render a fallback
  created_at: string;    // ISO 8601
  updated_at: string;    // ISO 8601
  message_count: number;
}

export interface ConversationListResponse {
  conversations: ConversationSummary[];
  count: number;
}

export async function getConversations(
  token: string,
): Promise<ConversationListResponse> {
  const response = await fetch(`${API_BASE_URL}/api/conversations`, {
    headers: {
      'Authorization': `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    if (response.status === 401) {
      throw new Error('Unauthorized: invalid or expired token');
    }
    const errorData: ErrorResponse = await response.json();
    throw new Error(errorData.error);
  }

  return response.json();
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

# Test 2: Simple query (no conversation_id)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": "What is diabetes?"}'

# Test 3: Follow-up query (with conversation_id)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": "What are the symptoms?", "conversation_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"}'

# Test 4: Patient data query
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

# Test 7c: Delete a conversation (replace UUID with a real conversation_id)
curl -X DELETE http://localhost:8080/api/conversation/3fa85f64-5717-4562-b3fc-2c963f66afa6 \
  -H "Authorization: Bearer $TOKEN" \
  -i

# Expected: HTTP/1.1 204 No Content, empty body

# Test 7d: Second delete on same ID (should return 404)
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
# Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS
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

Planned API additions (response streaming, conversation title generation) are tracked in [`docs/plans/orchestrator_pr_plans.md`](plans/orchestrator_pr_plans.md).

---

## Notes

- **Conversation storage**: PostgreSQL (`user_data` database). Conversations persist across container restarts. Conversations inactive for more than `CONV_RETENTION_DAYS` days (default: 30) are automatically removed.
- **Rate limiting**: Keyed by JWT `sub` claim. `POST /api/query` is limited to 20 requests per minute (Bedrock calls are expensive). Conversation management endpoints (`GET /api/conversation/{id}`, `GET /api/conversations`, `DELETE /api/conversation/{id}`) are limited to 100 requests per minute. Each endpoint has its own independent bucket — conversation calls do not count against the query limit. Rate limit state resets on container restart. Returns `429 Too Many Requests` when exceeded.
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
