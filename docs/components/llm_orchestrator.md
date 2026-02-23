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

**Status:** 🚧 Not yet implemented - coming in Phase 2-3

## Setup

1. **Navigate to component**
   ```bash
   cd llm-orchestrator
   ```

2. **Create .env file**
   ```bash
   AWS_REGION=us-east-1
   BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1:0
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
```
llm-orchestrator/
├── Dockerfile
├── requirements.txt
├── src/
│   ├── main.py             # FastAPI entry point
│   ├── routers/
│   │   └── query.py        # Query endpoint
│   ├── services/
│   │   ├── bedrock.py      # AWS Bedrock API client
│   │   ├── rag.py          # RAG retrieval logic
│   │   └── mcp.py          # MCP tool invocation
│   └── utils/
│       ├── prompts.py      # Prompt templates
│       └── routing.py      # Query classification logic
└── tests/
```

### Core Logic: Query Routing

Your main challenge is deciding how to route queries:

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

### Calling AWS Bedrock

```python
# src/services/bedrock.py
import boto3

bedrock = boto3.client('bedrock-runtime')

def query_claude(prompt: str, context: dict):
    response = bedrock.invoke_model(
        modelId=os.getenv('BEDROCK_MODEL_ID'),
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 1024,
            "messages": [{
                "role": "user",
                "content": prompt
            }]
        })
    )
    return json.loads(response['body'].read())
```

### Querying Bedrock Knowledge Base

```python
# src/services/rag.py
import boto3

bedrock_agent = boto3.client('bedrock-agent-runtime')

def retrieve_documents(query: str):
    response = bedrock_agent.retrieve_and_generate(
        input={'text': query},
        retrieveAndGenerateConfiguration={
            'type': 'KNOWLEDGE_BASE',
            'knowledgeBaseConfiguration': {
                'knowledgeBaseId': os.getenv('BEDROCK_KB_ID'),
                'modelArn': f"arn:aws:bedrock:{region}::foundation-model/{model_id}"
            }
        }
    )
    return response
```

### Calling MCP Tools

```python
# src/services/mcp.py
import httpx

async def call_mcp_tool(tool_name: str, params: dict):
    mcp_url = os.getenv('MCP_SERVER_URL')
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{mcp_url}/tools/{tool_name}",
            json=params
        )
        return response.json()
```

### Prompt Engineering

You'll need to craft prompts that combine RAG and MCP results:

```python
# src/utils/prompts.py
SYSTEM_PROMPT = """
You are a healthcare AI assistant. Answer the user's question using the provided context.

Context from clinical documents:
{rag_results}

Context from patient database:
{mcp_results}

User question: {user_query}

Provide a clear answer with citations [1], [2], etc.
"""
```

### API Contract with Chat UI

Define clear request/response format:

**Request:**
```json
POST /api/query
{
  "query": "What is patient 123's blood pressure?",
  "conversation_id": "optional-session-id"
}
```

**Response:**
```json
{
  "response": "Patient 123's most recent blood pressure reading was 120/80 mmHg on 2024-01-15 [1].",
  "sources": [
    {
      "type": "mcp",
      "tool": "patient_labs",
      "citation": "[1]"
    }
  ]
}
```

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

**Q: Should I use streaming responses?**
A: Start without streaming. Add later if needed for better UX.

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
A: Local: stdout (view with `docker compose logs llm-orchestrator`)
Production: AWS CloudWatch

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
   ```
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
