# LLM Orchestrator

## General

The LLM Orchestrator is the brain of the system. It receives queries from the Chat UI, decides whether to use RAG (documents), MCP (database), or both, calls AWS Bedrock, and returns unified responses.

**Key responsibilities:**

- Receive queries from Chat UI
- Route queries to appropriate data sources (RAG, MCP, or both)
- Call AWS Bedrock API (Claude model) with context
- Manage conversation history
- Return responses with citations
- Handle errors and fallback logic

**Tech stack:** Python, FastAPI, boto3 (AWS SDK)

**Status:** Phase 2 complete — agentic routing with MCP + RAG tool integration

## Setup

For general project setup (Docker, containers, environment), see `docs/setup.md`.

The orchestrator's environment variables are defined in `infra/docker/.env` (template: `.env.example`). Key variables this component reads:

| Variable           | Purpose                                                        | Notes                                                                                                                                                                    |
| ------------------ | -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `API_KEY`          | Auth token for API access                                      | Any string in local dev                                                                                                                                                  |
| `DEV_MODE`         | Set `true` to bypass auth entirely                             | Local dev only — container refuses to start without `API_KEY` or `DEV_MODE`                                                                                              |
| `AWS_REGION`       | AWS region                                                     | Default: `us-east-1`                                                                                                                                                     |
| `BEDROCK_MODEL_ID` | Claude model ID                                                | Cross-region prefix required (e.g. `us.anthropic.claude-sonnet-4-6`)                                                                                                     |
| `BEDROCK_KB_ID`    | Bedrock Knowledge Base ID                                      | Get from AWS or ask in discord                                                                                                                                           |
| `MCP_SERVER_URL`   | MCP server endpoint                                            | Set by docker-compose to `http://mcp-server:8000`                                                                                                                        |
| `FRONTEND_URL`     | Optional extra CORS origin                                     | Added to the allow-list alongside localhost ports                                                                                                                        |
| `OBS_LOG_TARGET`   | Routes observability logs and optional response debug payloads | `off`, `container`, `cloudwatch`, `container+cloudwatch`, `container+response`, `cloudwatch+response`, `container+cloudwatch+response`; defaults to `container+response` |

Verify it's running: `curl http://localhost:8080/health`

### AWS Credentials Configuration

The orchestrator requires AWS credentials to access Bedrock services for RAG queries.

#### Development Without AWS Access

For frontend or MCP development, you can run the orchestrator without AWS credentials:

1. Leave placeholder values in `.env` (e.g., `your_access_key_here`)
2. The orchestrator will start normally and log: `"AWS credentials appear to be placeholder values"`
3. `/api/query` will return 503 "Query service is not configured"
4. Other endpoints (e.g., `/health`) continue to work normally

This allows parallel development — frontend and MCP teams can work locally without needing AWS access.

#### Configuring Real Credentials

Once you have AWS access:

1. Update `infra/docker/.env` with real AWS credentials and Knowledge Base ID:

   ```bash
   AWS_ACCESS_KEY_ID=EXAMPLEAIOSFODNN7
   AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
   BEDROCK_KB_ID=kb-abc123def456
   ```

2. Restart: `docker compose restart orchestrator` (from `infra/docker/`)

#### Error Response Codes

When queries fail, the orchestrator returns specific HTTP status codes:

- **503 Service Unavailable**: RAG not configured (placeholder/missing credentials)
- **502 Bad Gateway**: AWS service failure (invalid credentials, network error, KB not found)
- **500 Internal Server Error**: Unexpected error (check container logs)

All error responses include CORS headers to prevent browser CORS errors from masking the actual issue.

## Development

### Component Structure

```text
llm-orchestrator/
├── Dockerfile
├── requirements.txt
├── pytest.ini
├── src/
│   ├── main.py                 # FastAPI app, lifespan startup, routes
│   ├── models.py               # Pydantic request/response models
│   ├── conversation_manager.py # In-memory conversation store
│   ├── observability.py        # Structured events + metric payload helpers
│   └── services/
│       ├── bedrock_service.py  # Claude invocation via Bedrock Converse API
│       ├── rag_service.py      # Bedrock KB retrieval + presigned S3 URLs
│       ├── mcp_service.py      # MCP HTTP client + tool registry
│       └── query_router.py     # Agentic orchestration loop
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_bedrock_service.py
    │   ├── test_rag_service.py
    │   ├── test_mcp_service.py
    │   ├── test_query_router.py
    │   ├── test_conversation_manager.py
    │   └── test_models.py
    └── integration/
        ├── test_auth.py
        ├── test_health.py
        ├── test_conversation.py
        ├── test_query.py
        └── test_query_observability.py
```

### Request Flow

How a query moves through the code (`POST /api/query`) — **current Phase 2 flow**:

1. **`main.py:query_endpoint`** — auth/rate-limit checks, request lifecycle telemetry start, conversation resolution.
2. **`conversation_manager`** — get existing history (or create conversation) and keep TTL metadata updated.
3. **`query_router.process()`** — agentic Bedrock `tool_use` loop:
   - Bedrock decides whether to call RAG and/or MCP tools.
   - Router dispatches requested tools in parallel.
   - Tool results are sent back to Bedrock until `end_turn`.
4. **`rag_service.retrieve()` / `mcp_service.call_tool()`** — fetch document chunks and structured patient data.
5. **`query_router._assemble_sources()`** — merges/renumbers RAG + MCP sources.
6. **Back in `main.py`** — persist user + assistant messages, emit completion telemetry, return `QueryResponse`.

Request-level observability in PR2 emits:

- Event: `orchestrator.query.request.started`
- Event: `orchestrator.query.request.completed`
- Metric: `orchestrator.query.duration_ms` (structured metric payload in logs)

Observability routing is controlled by `OBS_LOG_TARGET` (default: `container+response`):

- `off`: disable structured observability emission
- `container`: emit structured events/metrics to container stdout (`docker compose logs`)
- `cloudwatch`: emit to local stdout and mirror the same payloads to CloudWatch
- `container+cloudwatch`: same as `cloudwatch` with explicit dual-target naming
- `container+response`: emit to container stdout and include raw captured events in `debug_observability` response field
- `cloudwatch+response`: emit to stdout + CloudWatch mirror and include `debug_observability`
- `container+cloudwatch+response`: full mirror + response debug payload

Correlation IDs come from `X-Request-ID` (preferred) or `X-Trace-ID`, with a generated fallback when headers are absent.

For a practical team workflow to diagnose slow queries by `request_id`, use:

- `docs/components/orchestrator_observability_runbook.md`

### Service Wiring

Services are created during app startup (lifespan) and stored on `app.state`:

```python
# In lifespan():
obs_config = load_observability_config(os.environ)
app.state.observability_config = obs_config

mcp_svc = MCPService(base_url=mcp_server_url)
app.state.mcp_service = mcp_svc

bedrock_svc = BedrockService(region=aws_region, model_id=bedrock_model_id)
rag_svc = RAGService(region=aws_region, kb_id=bedrock_kb_id)
app.state.query_router = QueryRouter(bedrock=bedrock_svc, rag=rag_svc, mcp=mcp_svc)
```

Endpoints access services via `request.app.state.<service>`. Keep this pattern for future service additions: create in lifespan, attach to `app.state`, use from endpoint handlers.

If Bedrock or Knowledge Base configuration is missing, `app.state.query_router` is set to `None` and `/api/query` returns 503.

### Code Conventions

- **Section comments** — `# ── Section Name ──────` separators for visual structure in source files
- **Module docstrings** — every `.py` file has a top-level docstring explaining its purpose
- **Models in `models.py`** — all Pydantic request/response models are centralized, not inline in route handlers
- **Typed exceptions** — services raise domain-specific errors (`BedrockServiceError`, `RAGServiceError`); endpoints catch and map to HTTP status codes
- **Logger namespacing** — `logging.getLogger("orchestrator.submodule")` (e.g. `orchestrator.bedrock`, `orchestrator.rag`)
- **Async wrapping** — all synchronous boto3 calls use `asyncio.to_thread()` so they don't block the event loop. New service code should follow this pattern.

### Error Handling

| Error                                  | Source                    | HTTP Status                             |
| -------------------------------------- | ------------------------- | --------------------------------------- |
| `BedrockServiceError`                  | `bedrock_service.py`      | 502 (upstream error)                    |
| `RAGServiceError`                      | `rag_service.py`          | 502 (knowledge base retrieval error)    |
| `MCPServiceError`                      | `mcp_service.py`          | 502 (patient data service error)        |
| `QueryRouterError`                     | `query_router.py`         | 502 (query routing failed)              |
| Unhandled `Exception`                  | Any                       | 500 (internal server error)             |
| `ValueError` from conversation manager | `conversation_manager.py` | 404 (conversation not found)            |
| Pydantic validation failure            | FastAPI / `models.py`     | 400 (custom handler converts 422 → 400) |
| Missing or invalid API key             | `main.py:require_api_key` | 401                                     |
| Rate limit exceeded                    | slowapi                   | 429                                     |
| `query_router is None`                 | `main.py`                 | 503 (service not configured)            |

**Note for frontend:** Error responses from `POST /api/query` with status 500 or 502 include a `conversation_id` field alongside the `error` field. This allows the client to preserve the conversation and let the user retry. See [api_specification.md](../api_specification.md) for the `QueryErrorResponse` interface.

All error responses include CORS headers via the global exception handler, ensuring browsers display the actual error instead of CORS policy errors.

**Bedrock throttle retry:** `BedrockService.converse()` automatically retries `ThrottlingException` with exponential backoff (up to 3 attempts: 1s, 2s, 4s delays). Non-throttle errors raise immediately. This is transparent to callers.

### Testing

#### Manual Testing Checklist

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

#### Automated Tests

Tests run inside the Docker container (pytest is not installed on the host):

```bash
docker exec capstone-orchestrator python -m pytest --tb=short -q
```

**Test fixtures** (`tests/conftest.py`):

- **`client`** — FastAPI `TestClient` with `DEV_MODE=true` (auth bypassed). Use for all non-auth tests.
- **`auth_client`** — `TestClient` with `DEV_MODE` disabled and a freshly generated `API_KEY`. Has `c.test_api_key` attribute. Use for auth-specific tests.

**Dependency injection for mocking**: Services accept optional `client` params so tests can inject mock boto3 clients without patching:

```python
# Production: creates real boto3 client
svc = BedrockService(region="us-east-1", model_id="us.anthropic.claude-sonnet-4-6")

# Test: inject a mock
svc = BedrockService(region="us-east-1", model_id="test", client=mock_bedrock_client)
```

`RAGService` accepts both `client` (for bedrock-agent-runtime) and `s3_client` (for presigned URLs).

**Test organization**: Unit tests mock service dependencies; integration tests use the full FastAPI app via `TestClient`.

### API Contract

See `docs/api_specification.md` for the full API reference — endpoints, authentication, rate limiting, request/response schemas, and curl examples.

### Roadmap

Phase 2 work (MCP integration, agentic routing, RAG-as-tool refactor) is fully planned in [`docs/plans/phase_2_orchestrator.md`](../plans/phase_2_orchestrator.md). That document covers all files to modify, step-by-step implementation, testing strategy, and cross-team coordination.

Longer-term backlog (not yet planned): streaming responses, persistent conversation storage, AWS-managed rate limiting.

## Q&A

**Q: How do I add a new Python dependency?**
A: Add to requirements.txt and notify Infra lead for container rebuild.

**Q: How do I test without AWS credentials?**
A: Inject mock clients via the constructor params rather than patching:

```python
mock_client = MagicMock()
mock_client.converse.return_value = {"output": {"message": {"content": [{"text": "response"}]}}}
svc = BedrockService(region="us-east-1", model_id="test", client=mock_client)
```

**Q: How do I handle Bedrock rate limits?**
A: This is handled automatically. `BedrockService.converse()` retries `ThrottlingException` with exponential backoff (3 attempts, 1s/2s/4s delays). Non-throttle errors raise `BedrockServiceError` immediately. No caller changes needed.

**Q: What if both RAG and MCP return no results?**
A: Return a helpful message: "I couldn't find information about that. Please try rephrasing your question."

**Q: Where do logs go?**
A: `OBS_LOG_TARGET=container` writes to stdout (view with `docker compose logs llm-orchestrator`). `OBS_LOG_TARGET=cloudwatch` and `container+cloudwatch` keep container stdout and mirror the same structured payloads to AWS CloudWatch.

**Q: How do we quickly diagnose why one query was slow?**
A: Use the 5-minute `request_id` workflow in `docs/components/orchestrator_observability_runbook.md`. It walks through request-level completion, router summary, and service boundary durations (Bedrock/RAG/MCP) so a teammate can identify dominant latency source quickly.

---

## Future Enhancement: Permanent Document URLs (CloudFront)

Currently, source citations include a `url` field populated with a **presigned S3 URL** valid
for 1 hour. This is Option 1 — it works today with no extra infrastructure, but the URL
expires and cannot be bookmarked.

**Option 2** (recommended for production) is to serve RAG documents through a **CloudFront
distribution**, giving each document a permanent, cacheable HTTPS URL.

### Why CloudFront?

- URLs never expire — no need to regenerate on every query
- Faster delivery via CDN edge caching
- Can restrict access with CloudFront signed URLs/cookies if needed
- Simpler frontend: URL is stable and can be bookmarked or shared

### How to implement

1. Create a CloudFront distribution pointing at the RAG documents S3 bucket with an OAC
   (Origin Access Control) so only CloudFront can read from the bucket directly.

2. Add the distribution base URL to the environment:

   ```bash
   CLOUDFRONT_BASE_URL=https://<distribution-id>.cloudfront.net
   ```

3. In `RAGService.__init__`, replace the S3 client with a `cloudfront_base_url` string param:

   ```python
   def __init__(self, ..., cloudfront_base_url: str | None = None) -> None:
       ...
       self._cloudfront_base_url = cloudfront_base_url
   ```

4. Replace `_presign()` with `_document_url()`:

   ```python
   def _document_url(self, s3_uri: str) -> str:
       if not s3_uri or not self._cloudfront_base_url:
           return ""
       key = s3_uri.removeprefix("s3://").partition("/")[2]
       return f"{self._cloudfront_base_url}/{key}"
   ```

5. In `src/main.py` lifespan startup, pass the env var:

   ```python
   app.state.rag_service = RAGService(
       bedrock_svc,
       region=aws_region,
       kb_id=bedrock_kb_id,
       cloudfront_base_url=os.getenv("CLOUDFRONT_BASE_URL"),
   )
   ```

6. Remove the S3 client — no boto3 call needed at query time. The orchestrator IAM role
   no longer needs `s3:GetObject` on the docs bucket (CloudFront handles that).

### IAM notes

- CloudFront distribution: add OAC with `s3:GetObject` permission on the docs bucket
- Orchestrator task role: remove `s3:GetObject` from docs bucket (no longer needed)
- Orchestrator task role: keep `bedrock:*` and `bedrock-agent-runtime:*` permissions
