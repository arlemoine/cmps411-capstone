# LLM Orchestrator

## General

The LLM Orchestrator is the brain of the system. It receives queries from the Chat UI, decides whether to use RAG (documents), MCP (database), or both, calls AWS Bedrock, and returns unified responses.

**Key responsibilities:**

- Receive queries from Chat UI
- Route queries to appropriate data sources (RAG, MCP, or both)
- Call AWS Bedrock API (Claude model) with context
- Manage conversation history (PostgreSQL-backed, per-user)
- Return responses with citations
- Handle errors and fallback logic

**Tech stack:** Python, FastAPI, boto3 (AWS SDK)

**Status:** Phase 2 complete — agentic routing with MCP + RAG tool integration, JWT auth, and PostgreSQL conversation persistence

## Setup & Development

For general project setup, including Docker and running services, refer to the [main setup guide](../../docs/setup.md).

### Environment Variables

The Orchestrator uses several environment variables for configuration. These are typically defined in an `.env` file in the `infra/docker/` directory or managed via ECS task definitions in production.

| Variable                | Purpose                                                              |
| :---------------------- | :------------------------------------------------------------------- |
| `COGNITO_REGION`        | AWS region for Cognito (e.g., `us-east-1`)                           |
| `COGNITO_USER_POOL_ID`  | Cognito User Pool ID for JWT verification                            |
| `COGNITO_CLIENT_ID`     | Cognito App Client ID                                                |
| `USER_DB_URL`           | PostgreSQL connection string for `user_data` database                |
| `AWS_REGION`            | AWS region (e.g., `us-east-1`)                                       |
| `BEDROCK_MODEL_ID`      | Claude model ID (e.g., `us.anthropic.claude-sonnet-4-6`)             |
| `BEDROCK_KB_ID`         | Bedrock Knowledge Base ID                                            |
| `MCP_SERVER_URL`        | MCP server endpoint (e.g., `http://mcp-server:8000`)                 |
| `OBS_LOG_TARGET`        | Observability logging target (see [full docs](#observability) below) |

**AWS Credentials:** The orchestrator requires AWS credentials to access Bedrock services for RAG queries. Refer to the [main setup guide](../../docs/setup.md) for local configuration details.

### Project Structure

```text
llm-orchestrator/
├── Dockerfile
├── requirements.txt
├── pytest.ini
├── src/
│   ├── main.py                 # FastAPI app, lifespan startup, routes, rate limiting
│   ├── models.py               # Pydantic request/response models
│   ├── auth.py                 # JWT verification, UserPrincipal, get_current_user
│   ├── conversation_manager.py # In-memory store (retained for test fixtures only)
│   ├── observability.py        # Structured events + metric payload helpers
│   ├── repositories/
│   │   ├── base.py             # AbstractConversationRepository, ConversationNotFoundError
│   │   ├── postgres_conversation_repo.py  # PostgreSQL backend (runtime)
│   │   └── in_memory.py        # In-memory adapter (test fixtures only)
│   └── services/
│       ├── conversation_service.py  # User-scoped conversation access layer
│       ├── bedrock_service.py  # Claude invocation via Bedrock Converse API
│       ├── rag_service.py      # Bedrock KB retrieval + presigned S3 URLs
│       ├── mcp_service.py      # MCP HTTP client + tool registry
│       └── query_router.py     # Agentic orchestration loop
└── tests/
```

### Request Flow

A query from the Chat UI (`POST /api/query`) follows this path:

1. `main.py:query_endpoint` verifies the JWT, resolves the internal user ID, and validates the request.
2. `ConversationService` retrieves existing conversation history from PostgreSQL (or creates a new conversation).
3. `query_router.process()` initiates an agentic Bedrock `tool_use` loop, where Bedrock decides whether to call RAG and/or MCP tools.
4. `rag_service.retrieve()` or `mcp_service.call_tool()` fetch data as needed.
5. `query_router` assembles sources and Bedrock generates the final cited response.
6. `ConversationService` persists the user message and assistant response to PostgreSQL.

## API Specification

The full API contract, including endpoints, authentication, request/response schemas, and `curl` examples, is detailed in the [LLM Orchestrator API Specification](../../docs/api_specification.md).

## Observability

The Orchestrator includes detailed observability for request lifecycle and tool interactions. A dedicated runbook for triaging slow queries can be found in [docs/extra/orchestrator_observability_runbook.md](../../docs/extra/orchestrator_observability_runbook.md).

## Planning & Roadmap

Detailed plans for past and future development phases are available:

- [Active PR Plan](../../docs/plans/orchestrator_pr_plans.md)
- [Future Roadmap](../../docs/plans/future_orchestrator_roadmap.md)

## Testing

Automated tests are run using `pytest` inside the Docker container.

```bash
docker exec capstone-orchestrator python -m pytest --tb=short -q
```

Refer to the `tests/` directory for unit and integration test specifics.
