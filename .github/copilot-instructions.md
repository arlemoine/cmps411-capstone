# Capstone Copilot Instructions

## Build, test, and lint

- **Start the full local stack:** `cd infra/docker && docker compose up -d`
- **Chat UI dev server:** `cd chat-ui && npm run dev`
- **Chat UI build:** `cd chat-ui && npm run build`
- **LLM Orchestrator tests (documented path):** `docker exec capstone-orchestrator python -m pytest --tb=short -q`
- **LLM Orchestrator single test:** `docker exec capstone-orchestrator python -m pytest tests/integration/test_query.py::TestQueryEndpointBehaviour::test_query_returns_200 -q`
- **MCP Server tests (documented path):** `docker exec capstone-mcp-server python -m pytest --tb=short -q`
- **MCP Server single test:** `docker exec capstone-mcp-server python -m pytest tests/integration/test_tools.py::test_health_endpoint_no_auth_required -q`
- **Lint:** no dedicated repo lint script is checked in. `chat-ui` type-checks as part of `npm run build`.

## High-level architecture

- This repo is a Docker-first, multi-service system: `chat-ui` is the browser client, `llm-orchestrator` is the FastAPI backend that handles auth, conversation state, and Bedrock orchestration, and `mcp-server` is a separate FastAPI service exposing read-only patient/VA data tools against PostgreSQL.
- The request path is: browser UI -> `chat-ui/src/services/orchestrator.ts` -> `POST /api/query` in `llm-orchestrator/src/main.py` -> `QueryRouter` in `llm-orchestrator/src/services/query_router.py`. The router runs a Bedrock Converse `tool_use` loop, combining one RAG tool from `rag_service.py` with MCP tool definitions from `mcp_service.py`, dispatches requested tools in parallel, and returns a single response with citations.
- The orchestrator persists conversation history in the `user_data` PostgreSQL database via `PostgresConversationRepository`, after resolving the authenticated Cognito `sub` to an internal `users.id`.
- The MCP server exposes `/tools/*` endpoints from `mcp-server/main.py`; each tool lives under `mcp-server/tools/<tool_name>/`, uses SQLAlchemy/database helpers, and logs PHI access through `core/audit.py`. `/tools/metadata` reads each tool's `meta.yaml`.
- `infra/docker/docker-compose.yml` is the runtime wiring source of truth: the browser hits the orchestrator on `localhost:8080`, the orchestrator reaches the MCP server at `http://mcp-server:8000`, and source directories are bind-mounted into containers for live reload.

## Key conventions

- **Trust code and compose wiring over stale docs for frontend config.** `chat-ui/src/services/orchestrator.ts` and `infra/docker/docker-compose.yml` use `VITE_API_BASE_URL`; `chat-ui/README.md` still mentions `VITE_API_URL`.
- **Both Python backends expect Cognito access tokens, not ID tokens.** Auth validation in `llm-orchestrator/src/auth.py` and `mcp-server/core/auth.py` checks `token_use == "access"`.
- **MCP tools are defined in multiple places.** Adding or renaming a tool requires coordinated updates in:
  1. `mcp-server/tools/<tool_name>/tool.py`
  2. `mcp-server/tools/<tool_name>/meta.yaml`
  3. `mcp-server/main.py` router registration
  4. `llm-orchestrator/src/services/mcp_service.py` Bedrock tool registry
- **`meta.yaml` is metadata, not automatic enforcement.** `/tools/metadata` reads it for discovery, but current tool routes generally enforce authentication with `get_current_user`; role rules in `required_roles` are not auto-wired into route dependencies.
- **Conversation access is intentionally non-enumerating.** `ConversationService` binds `user_id` per request, and the repository treats missing conversations and cross-user access the same way instead of exposing ownership.
- **Conversation message sources are stored as JSONB with explicit serialization.** In `postgres_conversation_repo.py`, writes use `json.dumps(...)` plus a `::jsonb` cast; reads come back deserialized from `asyncpg`.
- **Orchestrator tests rely on FastAPI dependency overrides.** The shared pattern in `llm-orchestrator/tests/conftest.py` is overriding `get_current_user` via `app.dependency_overrides` instead of changing runtime auth logic for tests.
- **Prefer updating existing docs when setup/env/architecture changes.** Root and component READMEs are the expected documentation surface; do not add new markdown notes unless explicitly requested.
