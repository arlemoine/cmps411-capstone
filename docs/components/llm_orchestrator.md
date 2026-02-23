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

**Status:** 🔄 Phase 1 in progress — RAG query endpoint complete, MCP integration upcoming

## Setup

1. **Navigate to component**

   ```bash
   cd llm-orchestrator
   ```

2. **Create .env file**

   ```bash
   API_KEY=dev-secret-key          # Required for auth (any string works in local dev)
   DEV_MODE=true                   # Set true to bypass API key auth entirely (local dev only)
   AWS_REGION=us-east-1
   BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-6  # Cross-region prefix required
   BEDROCK_KB_ID=<get-from-rag-team>
   MCP_SERVER_URL=http://mcp-server:8000
   ```

3. **Start via Docker** (from infra/docker/)

   ```bash
   docker compose up llm-orchestrator
   ```

4. **Verify service is running**

   ```bash
   curl http://localhost:8080/health
   ```

## Development

### Project Structure

```text
llm-orchestrator/
├── Dockerfile
├── requirements.txt
├── api_spec.yaml               # OpenAPI 3.0 spec
├── pytest.ini
├── src/
│   ├── main.py                 # FastAPI app, lifespan startup, routes
│   ├── models.py               # Pydantic request/response models
│   ├── conversation_manager.py # In-memory conversation store
│   └── services/
│       ├── bedrock_service.py  # Claude invocation via Bedrock
│       ├── rag_service.py      # Bedrock KB retrieval + presigned S3 URLs
│       ├── mcp_service.py      # Stub — MCP integration upcoming
│       └── query_router.py     # Stub — query routing upcoming
└── tests/
    ├── conftest.py
    ├── unit/
    │   ├── test_bedrock_service.py
    │   ├── test_rag_service.py
    │   ├── test_conversation_manager.py
    │   └── test_models.py
    └── integration/
        ├── test_auth.py
        ├── test_health.py
        ├── test_conversation.py
        └── test_query.py
```

### Current Implementation

What's working and where to find it:

- **`bedrock_service.py`** — Invokes Claude via `bedrock-runtime.invoke_model()`
- **`rag_service.py`** — Retrieves from Bedrock KB via `bedrock-agent-runtime.retrieve()`, generates presigned S3 URLs (1-hour expiry) for citation links
- **`conversation_manager.py`** — In-memory store; 1-hour TTL, max 10 messages per conversation, auto-cleanup every 15 min. State is lost on container restart.
- **`mcp_service.py`** — Stub, not yet wired
- **`query_router.py`** — Stub, not yet wired

**Conversation ID format:** must match `^conv_[a-z0-9]{12}$`

**Rate limit:** 20 requests/minute per API key (enforced in `main.py`)

### Core Logic: Query Routing

The main orchestration challenge is deciding how to route queries:

**Query types:**

1. **Document-only:** "What are the treatment guidelines for diabetes?"
   - Route to: RAG (Bedrock Knowledge Base)

2. **Data-only:** "What is patient 123's current blood pressure?"
   - Route to: MCP tools

3. **Hybrid:** "Does patient 123 meet the criteria in the diabetes protocol?"
   - Route to: Both RAG and MCP, combine results

**Routing strategies:**

- Rule-based: Keyword detection (simple, fast)
- LLM-based: Use Claude to classify intent (flexible, slower)
- Hybrid: LLM decides which tools to use (recommended)

### API Contract

See `docs/api_specification.md` for the full API reference — endpoints, authentication, rate limiting, request/response schemas, and curl examples.

### Roadmap

Planned work for upcoming phases (not yet finalized):

- **MCP tool integration** — wire `mcp_service.py` and `query_router.py`; enable hybrid RAG + database queries
- **Streaming responses** — stream tokens to the frontend for better UX
- **Persistent conversation storage** — replace in-memory store with a durable backend
- **AWS-managed rate limiting** — move rate limiting to API Gateway or similar
- **CloudFront for citation URLs** — replace presigned S3 URLs with permanent CloudFront URLs (see details below)

## Q&A

**Q: How do I add a new Python dependency?**
A: Add to requirements.txt and notify Infra lead for container rebuild.

**Q: How do I test without AWS credentials?**
A: Mock boto3 clients in tests:

```python
@mock_aws
def test_bedrock_query():
    # Test logic with mocked AWS
```

**Q: How do I handle Bedrock rate limits?**
A: Implement exponential backoff retry logic:

```python
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def call_bedrock(...):
    # API call
```

**Q: What if both RAG and MCP return no results?**
A: Return a helpful message: "I couldn't find information about that. Please try rephrasing your question."

**Q: How do I test integration with other components?**
A: Start with mock responses, then test against real services once they're ready. Coordinate with Chat UI and MCP teams on API contracts.

**Q: Where do logs go?**
A: Local: stdout (view with `docker compose logs llm-orchestrator`). Production: AWS CloudWatch.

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
