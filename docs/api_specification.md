# LLM Orchestrator API Specification (Phase 1)

## Overview

The LLM Orchestrator exposes a simple REST API that the Chat UI consumes. It abstracts all complexity of RAG (Bedrock Knowledge Base), MCP (database tools), and AWS Bedrock integration behind a unified interface.

**Phase 1 Scope:**

- Non-streaming request/response
- In-memory conversation management (lost on restart)
- Simple health check
- Basic query endpoint with citations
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

All API endpoints require authentication via API key, except for the health check endpoint.

**How to authenticate:**

- Include the API key in the `X-API-Key` header with every request to protected endpoints
- The API key is configured via the `API_KEY` environment variable on the server
- Health check (`/health`) does not require authentication (available for monitoring tools)

**Protected endpoints:**

- `POST /api/query` - Requires API key
- `GET /api/conversation/{conversation_id}` - Requires API key

**Error responses:**

- `401 Unauthorized` - Missing or invalid API key

**Development mode:**
Set `DEV_MODE=true` to explicitly bypass authentication in local development. The server will log a prominent warning on startup when this flag is set.

If `API_KEY` is not set and `DEV_MODE` is not `true`, the server will **refuse to start**. This is intentional — the previous behavior of silently disabling auth when `API_KEY` was unset could lead to accidentally deploying an unprotected service.

---

## CORS (Cross-Origin Resource Sharing)

The API is configured to accept requests from the frontend application, which runs on a different origin (port) during development.

**Why CORS is needed:**

The frontend (React) and backend (FastAPI) run on different ports, which browsers treat as different origins. Without CORS configuration, browsers block these cross-origin requests for security reasons. Additionally, the custom `X-API-Key` header requires CORS preflight approval.

**CORS Settings:**

- **Allowed Origins**: Frontend URLs (e.g., `http://localhost:3000`, `http://localhost:5173`)
- **Allowed Methods**: `GET`, `POST`, `DELETE`, `OPTIONS`
- **Allowed Headers**: `Content-Type`, `X-API-Key`
- **Allow Credentials**: `false` (not needed with API key auth)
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
```
X-API-Key: your-api-key-here
Content-Type: application/json
```

**Request Body:**
```json
{
  "query": "What is patient 12345's current blood pressure?",
  "conversation_id": "conv_abc123xyz"  // Optional - auto-generated if omitted
}
```

**Field Details:**

- `query` (required): The user's question or prompt
- `conversation_id` (optional): ID for multi-turn conversations. If omitted, a new ID is generated and returned. Generating a new conversation ID indicates the start of a new conversation. Subsequent queries with the same conversation ID will maintain context.

**Response (Success):**
```json
{
  "conversation_id": "conv_abc123xyz",
  "response": "Patient 12345's most recent blood pressure reading was 120/80 mmHg, recorded on January 15, 2024 [1]. According to current clinical guidelines, this is within the normal range for adults [2].",
  "sources": [
    {
      "citation": "[1]",
      "type": "mcp",
      "description": "Patient Labs Database Query",
      "metadata": {
        "tool": "patient_labs",
        "query_date": "2024-01-15"
      }
    },
    {
      "citation": "[2]",
      "type": "rag",
      "description": "Clinical Guidelines for Hypertension Management 2024",
      "metadata": {
        "document_id": "doc_hypertension_2024",
        "page": 12
      }
    }
  ]
}
```

**Response (No Results Found):**
```json
{
  "conversation_id": "conv_abc123xyz",
  "response": "I couldn't find specific information about that. Could you please rephrase your question or provide more details?",
  "sources": []
}
```

**Error Response:**
```json
{
  "error": "Query text cannot be empty"
}
```

**Status Codes:**

- `200 OK` - Query processed successfully
- `400 Bad Request` - Invalid request (empty query, invalid format)
- `401 Unauthorized` - Missing or invalid API key
- `429 Too Many Requests` - Rate limit exceeded
- `500 Internal Server Error` - Server error
- `502 Bad Gateway` - Upstream service (Bedrock/MCP) error
- `503 Service Unavailable` - Service temporarily unavailable

---

### 3. Get Conversation History

**Purpose:** Retrieve conversation history for a specific conversation ID

**Authentication:** Required

```http
GET /api/conversation/{conversation_id}
```

**Request Headers:**

```http
X-API-Key: your-api-key-here
```

**Path Parameters:**

- `conversation_id` (required): The conversation to retrieve

**Response (Success):**
```json
{
  "conversation_id": "conv_abc123xyz",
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
          "type": "mcp",
          "description": "Patient Labs Query",
          "metadata": {
            "tool": "patient_labs",
            "query_date": "2024-01-15"
          }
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
          "type": "mcp",
          "description": "Patient Labs Query",
          "metadata": {
            "tool": "patient_labs",
            "query_date": "2024-01-15"
          }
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
- `401 Unauthorized` - Missing or invalid API key
- `404 Not Found` - Conversation doesn't exist or expired
- `429 Too Many Requests` - Rate limit exceeded

---

## Request/Response Flow

### Typical Query Flow

```
1. Frontend → POST /api/query
   {
     "query": "Does patient 123 meet diabetes protocol criteria?"
   }

2. Orchestrator Processing:
   a. Auto-generate conversation_id if not provided
   b. Retrieve conversation history (last 10 messages)
   c. Determine if RAG, MCP, or both are needed
   d. If RAG: Query Bedrock Knowledge Base for document chunks
   e. If MCP: Call appropriate MCP tools for structured data
   f. Build prompt with conversation history + RAG results + MCP results
   g. Call Bedrock Claude API
   h. Extract citations from response
   i. Store conversation turn in memory

3. Orchestrator → Frontend Response
   {
     "conversation_id": "conv_abc123",
     "response": "Yes, patient 123 meets the criteria [1][2]...",
     "sources": [...]
   }
```

---

## Frontend Integration

### TypeScript API Client

```typescript
// src/api/orchestrator.ts

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8080';
const API_KEY = import.meta.env.VITE_API_KEY || '';

export interface QueryRequest {
  query: string;
  conversation_id?: string;
}

export interface Source {
  citation: string;
  type: 'rag' | 'mcp';
  description: string;
  metadata: Record<string, any>;
}

export interface QueryResponse {
  conversation_id: string;
  response: string;
  sources: Source[];
}

export interface ErrorResponse {
  error: string;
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

export async function sendQuery(request: QueryRequest): Promise<QueryResponse> {
  const response = await fetch(`${API_BASE_URL}/api/query`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-API-Key': API_KEY,
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    if (response.status === 401) {
      throw new Error('Unauthorized: Invalid API key');
    }
    const errorData: ErrorResponse = await response.json();
    throw new Error(errorData.error);
  }

  return response.json();
}

export async function checkHealth() {
  const response = await fetch(`${API_BASE_URL}/health`);
  return response.json();
}

export async function getConversation(
  conversationId: string
): Promise<ConversationHistoryResponse> {
  const response = await fetch(
    `${API_BASE_URL}/api/conversation/${conversationId}`,
    {
      headers: {
        'X-API-Key': API_KEY,
      },
    }
  );

  if (!response.ok) {
    if (response.status === 401) {
      throw new Error('Unauthorized: Invalid API key');
    }
    if (response.status === 404) {
      throw new Error('Conversation not found');
    }
    const errorData: ErrorResponse = await response.json();
    throw new Error(errorData.error);
  }

  return response.json();
}
```

### React Component Example

```typescript
// src/components/ChatInterface.tsx

import { useState } from 'react';
import { sendQuery, type QueryResponse, type Source } from '../api/orchestrator';

export function ChatInterface() {
  const [query, setQuery] = useState('');
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [messages, setMessages] = useState<Array<{
    role: 'user' | 'assistant';
    content: string;
    sources?: Source[];
  }>>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async () => {
    if (!query.trim()) return;

    // Add user message
    setMessages(prev => [...prev, { role: 'user', content: query }]);
    setLoading(true);
    setError(null);

    try {
      const response: QueryResponse = await sendQuery({
        query,
        conversation_id: conversationId,
      });

      // Update conversation ID if this is the first message
      if (!conversationId) {
        setConversationId(response.conversation_id);
      }

      // Add assistant response
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: response.response,
        sources: response.sources,
      }]);

      setQuery('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'An error occurred');
    } finally {
      setLoading(false);
    }
  };

  const handleNewChat = () => {
    setConversationId(undefined);
    setMessages([]);
  };

  return (
    <div className="chat-interface">
      <button onClick={handleNewChat}>New Chat</button>

      <div className="messages">
        {messages.map((msg, idx) => (
          <div key={idx} className={`message ${msg.role}`}>
            <strong>{msg.role === 'user' ? 'You' : 'AI'}:</strong> {msg.content}
            {msg.sources && msg.sources.length > 0 && (
              <div className="sources">
                <strong>Sources:</strong>
                {msg.sources.map((source, i) => (
                  <span key={i} className="source" title={source.description}>
                    {source.citation} ({source.type})
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {error && <div className="error">{error}</div>}

      <div className="input-area">
        <input
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyPress={e => e.key === 'Enter' && !loading && handleSubmit()}
          placeholder="Ask a question..."
          disabled={loading}
        />
        <button onClick={handleSubmit} disabled={loading || !query.trim()}>
          {loading ? 'Sending...' : 'Send'}
        </button>
      </div>
    </div>
  );
}
```

---

## Backend Implementation

### Project Structure

```
llm-orchestrator/
├── src/
│   ├── main.py                    # FastAPI entry point
│   ├── models.py                  # Pydantic request/response models
│   ├── conversation_manager.py    # In-memory conversation storage
│   └── services/
│       ├── query_router.py        # Determines RAG vs MCP routing
│       ├── rag_service.py         # Bedrock KB integration
│       ├── mcp_service.py         # MCP server client
│       └── bedrock_service.py     # Claude API calls
├── requirements.txt
└── Dockerfile
```

### Dependencies

```txt
# requirements.txt
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
boto3>=1.28.0           # AWS SDK
httpx>=0.25.0           # HTTP client for MCP
pydantic>=2.0.0         # Request/response validation
python-dotenv>=1.0.0    # Environment variables
slowapi>=0.1.9          # In-memory rate limiting
```

**Key libraries:**
- **FastAPI**: Web framework with async support
- **boto3**: AWS SDK for Bedrock and Bedrock Knowledge Base
- **httpx**: Async HTTP client for calling MCP server
- **slowapi**: Simple in-memory rate limiting (per API key)
- **uvicorn**: ASGI server for running FastAPI

### FastAPI Entry Point

```python
# src/main.py
from fastapi import FastAPI, HTTPException, Header, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import os
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

app = FastAPI(title="LLM Orchestrator", version="0.1.0")

# Rate Limiting Configuration
# Uses API key from header for rate limit keying (falls back to IP if no key)
def rate_limit_key(request: Request):
    """Extract API key from header for rate limiting, fallback to IP"""
    api_key = request.headers.get("X-API-Key")
    return api_key if api_key else get_remote_address(request)

limiter = Limiter(key_func=rate_limit_key, default_limits=["20/minute"])
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Configuration
origins = [
    "http://localhost:3000",      # React dev server (common)
    "http://localhost:5173",      # Vite dev server (default)
    "http://localhost:4173",      # Vite preview
]

# Add production origin from environment variable if set
if production_origin := os.getenv("FRONTEND_URL"):
    origins.append(production_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
    max_age=600,  # Cache preflight requests for 10 minutes
)

# Import services (to be implemented)
from conversation_manager import ConversationManager
from services.query_router import QueryRouter
from services.rag_service import RAGService
from services.mcp_service import MCPService
from services.bedrock_service import BedrockService

# Initialize services
conversations = ConversationManager()
query_router = QueryRouter()
rag_service = RAGService()
mcp_service = MCPService()
bedrock_service = BedrockService()

# Models
class QueryRequest(BaseModel):
    query: str
    conversation_id: Optional[str] = None

class Source(BaseModel):
    citation: str
    type: str  # "rag" or "mcp"
    description: str
    metadata: dict

class QueryResponse(BaseModel):
    conversation_id: str
    response: str
    sources: List[Source]

class ErrorResponse(BaseModel):
    error: str

# Startup validation
@app.on_event("startup")
async def startup_checks():
    dev_mode = os.getenv("DEV_MODE", "").lower() == "true"
    api_key = os.getenv("API_KEY")
    if not dev_mode and not api_key:
        raise RuntimeError(
            "API_KEY must be set. To bypass auth in local development, set DEV_MODE=true."
        )
    if dev_mode:
        print("WARNING: DEV_MODE=true — authentication is disabled. Do not use in production.")

# API Key Authentication
async def verify_api_key(x_api_key: str = Header(None)):
    """Verify API key from request header"""
    dev_mode = os.getenv("DEV_MODE", "").lower() == "true"
    if dev_mode:
        return  # Auth bypass in development
    expected_key = os.getenv("API_KEY")
    if x_api_key != expected_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key"
        )

# Endpoints
@app.get("/health")
async def health_check():
    """Health check endpoint - no rate limiting"""
    return {
        "status": "healthy",
        "version": "0.1.0",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }

@app.post("/api/query", response_model=QueryResponse)
@limiter.limit("20/minute")
async def query(request: Request, req: QueryRequest, api_key: None = Depends(verify_api_key)):
    # Validate query
    if not req.query or not req.query.strip():
        raise HTTPException(status_code=400, detail="Query text cannot be empty")

    # Create or retrieve conversation
    conv_id = req.conversation_id or conversations.create_conversation()

    try:
        # Get conversation history
        history = conversations.get_history(conv_id)

        # Determine routing strategy
        strategy = query_router.classify_query(req.query, history)

        # Gather context
        rag_results = []
        mcp_results = []

        if strategy in ["rag", "hybrid"]:
            rag_results = await rag_service.retrieve_documents(req.query)

        if strategy in ["mcp", "hybrid"]:
            mcp_results = await mcp_service.query_data(req.query, history)

        # Generate response with Claude
        response_text = await bedrock_service.generate_response(
            query=req.query,
            history=history,
            rag_context=rag_results,
            mcp_context=mcp_results
        )

        # Extract sources and citations
        sources = _build_sources(rag_results, mcp_results)

        # Store conversation turn
        conversations.add_message(conv_id, "user", req.query)
        conversations.add_message(conv_id, "assistant", response_text, sources=[s.dict() for s in sources])

        return QueryResponse(
            conversation_id=conv_id,
            response=response_text,
            sources=sources
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        # Log error internally
        print(f"Error processing query: {e}")
        raise HTTPException(status_code=500, detail="An error occurred processing your query")

@app.get("/api/conversation/{conversation_id}")
@limiter.limit("20/minute")
async def get_conversation(request: Request, conversation_id: str, api_key: None = Depends(verify_api_key)):
    """Get conversation history by ID"""
    try:
        history = conversations.get_history(conversation_id)
        return {
            "conversation_id": conversation_id,
            "messages": history,
            "message_count": len(history)
        }
    except ValueError:
        raise HTTPException(status_code=404, detail="Conversation not found")

def _build_sources(rag_results, mcp_results) -> List[Source]:
    """Convert RAG and MCP results into source citations"""
    sources = []
    citation_num = 1

    # Add MCP sources
    for result in mcp_results:
        sources.append(Source(
            citation=f"[{citation_num}]",
            type="mcp",
            description=result.get("description", "Database Query"),
            metadata={
                "tool": result.get("tool_name"),
                "query_date": datetime.utcnow().isoformat()
            }
        ))
        citation_num += 1

    # Add RAG sources
    for result in rag_results:
        sources.append(Source(
            citation=f"[{citation_num}]",
            type="rag",
            description=result.get("document_name", "Clinical Document"),
            metadata={
                "document_id": result.get("document_id"),
                "page": result.get("page_number")
            }
        ))
        citation_num += 1

    return sources
```

### Conversation Manager

```python
# src/conversation_manager.py
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import uuid

class ConversationManager:
    """Manages in-memory conversation history with TTL cleanup"""

    def __init__(self):
        self.conversations: Dict[str, dict] = {}
        self.max_history_messages = 10  # Keep last 10 messages
        self.ttl_hours = 1  # Conversations expire after 1 hour

    def create_conversation(self) -> str:
        """Create a new conversation and return its ID"""
        conv_id = f"conv_{uuid.uuid4().hex[:12]}"
        self.conversations[conv_id] = {
            "messages": [],
            "last_accessed": datetime.utcnow()
        }
        return conv_id

    def add_message(self, conv_id: str, role: str, content: str, sources: Optional[List[dict]] = None):
        """Add a message to the conversation"""
        if conv_id not in self.conversations:
            raise ValueError(f"Conversation {conv_id} not found")

        message = {
            "role": role,
            "content": content
        }
        if sources:
            message["sources"] = sources

        self.conversations[conv_id]["messages"].append(message)
        self.conversations[conv_id]["last_accessed"] = datetime.utcnow()

        # Keep only last N messages
        if len(self.conversations[conv_id]["messages"]) > self.max_history_messages:
            self.conversations[conv_id]["messages"] = \
                self.conversations[conv_id]["messages"][-self.max_history_messages:]

    def get_history(self, conv_id: str) -> List[dict]:
        """Get conversation history"""
        if conv_id not in self.conversations:
            raise ValueError(f"Conversation {conv_id} not found")

        self.conversations[conv_id]["last_accessed"] = datetime.utcnow()
        return self.conversations[conv_id]["messages"]

    def cleanup_old_conversations(self):
        """Remove conversations older than TTL (call periodically)"""
        cutoff = datetime.utcnow() - timedelta(hours=self.ttl_hours)
        self.conversations = {
            k: v for k, v in self.conversations.items()
            if v["last_accessed"] > cutoff
        }
```

### Prompt Engineering

```python
# Example prompt construction in bedrock_service.py

SYSTEM_PROMPT = """You are a healthcare AI assistant. Answer questions using the provided context from clinical documents and patient data.

IMPORTANT:
- Always cite your sources using [1], [2], etc.
- If information is not in the provided context, say so clearly
- For patient data, include dates and specific values
- For clinical guidelines, reference the document name

Context from clinical documents:
{rag_context}

Context from patient database:
{mcp_context}

Previous conversation:
{conversation_history}

User question: {user_query}

Provide a clear, accurate answer with inline citations [1], [2], etc."""

def build_prompt(query, history, rag_context, mcp_context):
    # Format conversation history
    history_text = "\n".join([
        f"{msg['role']}: {msg['content']}"
        for msg in history[-5:]  # Last 5 messages for context
    ])

    # Format RAG context
    rag_text = "\n".join([
        f"[Document {i+1}] {doc['content']}"
        for i, doc in enumerate(rag_context)
    ])

    # Format MCP context
    mcp_text = "\n".join([
        f"[Data {i+1}] {str(result)}"
        for i, result in enumerate(mcp_context)
    ])

    return SYSTEM_PROMPT.format(
        rag_context=rag_text or "No relevant documents found",
        mcp_context=mcp_text or "No database results",
        conversation_history=history_text or "No previous messages",
        user_query=query
    )
```

---

## Configuration

### Environment Variables

```bash
# .env file
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=<bedrock-model-id>
BEDROCK_KB_ID=<knowledge-base-id>
MCP_SERVER_URL=http://mcp-server:8000
API_KEY=<your-secret-api-key>
DEV_MODE=true                        # Set to true to bypass auth in local development
FRONTEND_URL=https://your-app.com    # Optional: Production frontend origin for CORS
```

**API Key Configuration:**

- Generate a secure random API key: `openssl rand -hex 32`
- Keep this value secret - never commit to git
- `API_KEY` is required unless `DEV_MODE=true` is set — the server will refuse to start if neither is configured
- In local development, set `DEV_MODE=true` in your `.env` file to bypass auth without needing a key
- Frontend must set `VITE_API_KEY` in `chat-ui/.env` to match the backend API key

**CORS Configuration:**

- `FRONTEND_URL` is optional for development (common ports already allowed: 3000, 5173, 4173)
- For production, set `FRONTEND_URL` to your deployed frontend domain (e.g., `https://your-app.com`)
- Never use wildcards (`*`) for allowed origins with authentication

### Hardcoded Defaults (Phase 1)

```python
# Configuration constants
TEMPERATURE = 0.7
MAX_SOURCES = 5
MAX_HISTORY_MESSAGES = 10
CONVERSATION_TTL_HOURS = 1
RATE_LIMIT = "20/minute"  # 20 requests per minute per API key
```

---

## Testing

### Manual Testing Checklist

- [ ] Health check returns 200 OK
- [ ] Query with no conversation_id auto-generates one
- [ ] Query with conversation_id maintains context
- [ ] Follow-up question uses previous context
- [ ] Citations are included in response
- [ ] Empty query returns 400 error
- [ ] Invalid conversation_id returns 400 error
- [ ] RAG-only query works (document question)
- [ ] MCP-only query works (patient data question)
- [ ] Hybrid query works (combines both sources)
- [ ] Get conversation history returns correct messages
- [ ] Get conversation with invalid ID returns 404
- [ ] Request without API key returns 401
- [ ] Request with invalid API key returns 401
- [ ] Request with valid API key succeeds
- [ ] Health check works without API key
- [ ] CORS preflight OPTIONS request returns correct headers
- [ ] POST request from allowed origin succeeds
- [ ] X-API-Key header is allowed in CORS preflight
- [ ] Rate limit enforced (21st request in 1 minute returns 429)

### Example Test Queries

```bash
# Test 1: Health check
curl http://localhost:8080/health

# Test 2: Simple query (no conversation_id)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key-here" \
  -d '{"query": "What is diabetes?"}'

# Test 3: Follow-up query (with conversation_id)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key-here" \
  -d '{"query": "What are the symptoms?", "conversation_id": "conv_abc123"}'

# Test 4: Patient data query
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key-here" \
  -d '{"query": "What is patient 12345'\''s blood pressure?"}'

# Test 5: Invalid query (empty)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key-here" \
  -d '{"query": ""}'

# Test 6: Get conversation history
curl http://localhost:8080/api/conversation/conv_abc123 \
  -H "X-API-Key: your-api-key-here"

# Test 7: Get non-existent conversation (should return 404)
curl http://localhost:8080/api/conversation/invalid_id \
  -H "X-API-Key: your-api-key-here"

# Test 8: Query without API key (should return 401)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is diabetes?"}'

# Test 9: Query with invalid API key (should return 401)
curl -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: invalid-key" \
  -d '{"query": "What is diabetes?"}'

# Test 10: CORS preflight request (should return CORS headers)
curl -X OPTIONS http://localhost:8080/api/query \
  -H "Origin: http://localhost:3000" \
  -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: Content-Type, X-API-Key" \
  -v

# Expected response headers:
# Access-Control-Allow-Origin: http://localhost:3000
# Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS
# Access-Control-Allow-Headers: Content-Type, X-API-Key

# Test 11: Rate limiting (send 21 requests rapidly, 21st should return 429)
for i in {1..21}; do
  curl -X POST http://localhost:8080/api/query \
    -H "Content-Type: application/json" \
    -H "X-API-Key: your-api-key-here" \
    -d '{"query": "Test rate limit"}' \
    -w "\nRequest $i: HTTP %{http_code}\n"
done

# Expected: First 20 requests return 200, 21st returns 429
```

---

## Future Enhancements (Phase 2+)

These features are **not** in Phase 1 scope but planned for future iterations:

**Authentication & Security:**

- **JWT Authentication** - Upgrade from API keys to JWT tokens with AWS Cognito
- **Role-Based Access Control (RBAC)** - Different permissions for doctors, nurses, administrators
- **Audit Logging** - Track which user accessed which patient data (HIPAA compliance)
- **User Management** - User registration, login, password reset flows

**Features:**

- **Streaming responses** - Use Server-Sent Events (SSE) for token-by-token streaming
- **File upload support** - Allow users to upload documents/images with queries
- **Conversation persistence** - Store conversations in DynamoDB/Redis for durability
- **Advanced routing options** - Let frontend specify RAG-only or MCP-only queries
- **Token usage tracking** - Expose token counts in API for monitoring
- **Confidence scores** - Return confidence metrics based on source quality
- **Advanced rate limiting** - AWS API Gateway rate limiting (managed service) or Redis-backed rate limiting for multi-container deployments
- **User feedback** - Thumbs up/down on responses for quality improvement
- **Context parameters** - Explicit patient_id/encounter_id in request
- **Request options** - Allow frontend to customize temperature, max_sources, etc.

---

## Notes

- **Conversation storage**: In-memory only. Conversations are lost when container restarts.
- **Conversation cleanup**: Run `conversations.cleanup_old_conversations()` periodically (e.g., every 15 minutes via background task)
- **Rate limiting**: In-memory rate limiting using `slowapi` library. 20 requests per minute per API key. Rate limits reset on container restart. Returns `429 Too Many Requests` when exceeded. For production, migrate to AWS API Gateway or Redis-backed rate limiting.
- **Error logging**: All errors should be logged internally but return simple error messages to frontend
- **Citations**: The orchestrator is responsible for parsing citation markers `[1]`, `[2]` from Claude's response and matching them to sources
- **New chat**: Frontend generates a new conversation by omitting `conversation_id` in next query

---

## Common Issues

### CORS Errors

**Symptom:** Browser console shows errors like `"CORS policy: No 'Access-Control-Allow-Origin' header is present"`

**Common causes:**

1. CORS middleware not configured in FastAPI
2. Frontend origin not in `allow_origins` list
3. Custom header (`X-API-Key`) not in `allow_headers`
4. Typo in origin URL (check trailing slashes)

**Solutions:**

1. **Verify CORS middleware is configured**
   - Check that `CORSMiddleware` is added to FastAPI app
   - Ensure middleware is added before route handlers
   - Confirm imports include `from fastapi.middleware.cors import CORSMiddleware`

2. **Check allowed origins**
   - Development: Verify `http://localhost:3000` or `http://localhost:5173` is in origins list
   - Production: Ensure `FRONTEND_URL` environment variable is set correctly
   - No trailing slashes in origin URLs

3. **Verify allowed headers**
   - Ensure `X-API-Key` is included in `allow_headers` list
   - Check browser Network tab for preflight OPTIONS request

4. **Test preflight request**

   ```bash
   curl -X OPTIONS http://localhost:8080/api/query \
     -H "Origin: http://localhost:3000" \
     -H "Access-Control-Request-Method: POST" \
     -H "Access-Control-Request-Headers: Content-Type, X-API-Key" \
     -v
   ```

**Development vs Production:**

- **Development**: Use `http://localhost:3000` (or port where frontend runs)
- **Production**: Set `FRONTEND_URL=https://your-app.com` in environment variables

**Common mistakes:**

- Forgetting to restart backend after adding CORS middleware
- Using `allow_credentials=True` without specific origins
- Adding wildcard `*` to `allow_origins` (insecure with authentication)
- Not including both `Content-Type` AND `X-API-Key` in `allow_headers`

---

## Security Considerations

### Phase 1 (Current)

**API Key Authentication:**

- Simple header-based authentication (`X-API-Key`)
- Suitable for initial development and demo
- Protects against unauthorized access
- API key should be rotated regularly

**Limitations:**

- Cannot identify individual users
- No granular access control
- Key compromise affects entire system
- Single shared key for all users

**Best Practices:**

- Generate secure random keys: `openssl rand -hex 32`
- Never commit API keys to git
- Store keys in environment variables
- Use different keys for dev/staging/production
- Set `DEV_MODE=true` explicitly for local development (never in staging/production)

**HTTPS/TLS:**

TLS is enforced at the infrastructure level (AWS ALB), not in the application code. The container runs HTTP internally — this is the standard AWS/Fargate pattern. In production, the ALB listener is configured for HTTPS and forwards traffic to the container over HTTP on the internal network. Never expose the container port directly to the internet without TLS at the edge.

**CORS Security:**

- Only allow specific trusted origins (never use wildcard `*`)
- Use explicit origin list for development (localhost ports)
- Set `FRONTEND_URL` environment variable for production origin
- Validate origin list regularly
- Different allowed origins for dev vs production environments

### Phase 2+ (Future)

**Planned Enhancements:**

- **JWT Authentication with AWS Cognito**
  - Token-based authentication
  - User identification and session management
  - Token expiration and refresh
  - Integration with existing identity providers

- **Role-Based Access Control (RBAC)**
  - Different permission levels (doctor, nurse, admin, etc.)
  - Granular access control per patient data
  - API endpoint-level permissions

- **Audit Logging**
  - Track which user accessed which patient data
  - HIPAA compliance support
  - Immutable audit trail
  - Query history per user

**Production Requirements:**

- HTTPS/TLS for all API traffic (mandatory for PHI)
- API key or JWT token validation on every request
- Audit logging of all patient data access
- Secure credential storage (AWS Secrets Manager)
- Regular security audits and penetration testing
- Compliance with HIPAA security requirements
