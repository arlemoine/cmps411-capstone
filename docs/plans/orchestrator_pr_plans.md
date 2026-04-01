# Orchestrator PR Plans

## Purpose

This document is the source of truth for active LLM Orchestrator planning.
It is optimized for cross-session continuity and near-term execution.

## Scope Rules

1. Keep implementation scope focused on `llm-orchestrator` unless explicitly expanded.
2. Treat this file as the active execution ledger for the next 1-2 weeks.
3. Track cross-cutting infra asks under "Infra Handoff" rather than making infra code edits from this plan.
4. Move deferred work to `docs/plans/future_orchestrator_roadmap.md`.

## Superseded Plans

The old phase planning docs were retired after implementation and consolidation.
Long-term items that are still relevant were moved into `docs/plans/future_orchestrator_roadmap.md`.

## Active Focus (March 2026)

### Major Development Focus

Implement authenticated user sessions and persistent conversation history in the existing FastAPI orchestrator with an incremental backend-first approach.

### Auth Policy Decision (March 24, 2026)

1. Remove runtime `DEV_MODE` authentication bypass from orchestrator.
2. Require real auth flow validation in local manual testing using dev Cognito users.
3. Allow test-only auth overrides in pytest fixtures/dependency overrides, not runtime env bypass.

### Required Capabilities

1. Accept Bearer JWT from the frontend.
2. Verify Cognito JWTs in FastAPI.
3. Resolve current authenticated user from verified claims.
4. Use authenticated user identity to load/save only that user's conversations.
5. Replace direct in-memory conversation access with a repository abstraction.
6. Add persistent conversation storage using DynamoDB.
7. Ensure endpoints never trust user identity in request body/query params.

### Non-Goals For This Slice

1. Rewriting QueryRouter or Bedrock/RAG/MCP orchestration logic.
2. Broad frontend auth UX redesign.
3. Expanding to unrelated orchestrator features tracked in long-term roadmap.

## Current Baseline (Code-Backed)

1. FastAPI entrypoint and route wiring: `llm-orchestrator/src/main.py`.
2. Protected routes currently use API key dependency `require_api_key` in `main.py`.
3. Conversations are currently process-local in-memory via `ConversationManager` in `llm-orchestrator/src/conversation_manager.py`.
4. Query orchestration lives in `llm-orchestrator/src/services/query_router.py` and remains stable during this effort.

## Execution Plan (Incremental PR Sequence)

### PR A: JWT Auth Foundation

Goal:

- Add Cognito JWT verification and current-user dependency at API boundary.

Likely files:

- `llm-orchestrator/src/main.py`
- `llm-orchestrator/src/models.py` (if adding typed user principal models)
- `llm-orchestrator/tests/conftest.py`
- `llm-orchestrator/tests/integration/test_auth.py`

Design notes:

- JWT-only protection for orchestrator protected endpoints.
- Derive identity from token claims only (recommended `sub`).
- Keep `/health` unauthenticated.
- Remove `DEV_MODE` runtime auth bypass and related startup/auth branching.
- Ensure frontend local workflow uses bearer tokens from dev Cognito accounts.

Verification:

- 401 on missing/invalid/expired token.
- 200 path with valid token.
- No token internals leaked in error responses.
- Runtime auth bypass path no longer exists in app code.
- Local manual test uses real token acquisition path (login -> bearer token -> protected endpoint access).

Merge criteria:

- Protected route auth switched from API key dependency to current-user dependency.
- Integration tests pass for valid and invalid token paths.
- Tests no longer rely on `DEV_MODE` for protected endpoint access.

### PR B: Repository Abstraction + In-Memory Adapter

Goal:

- Introduce conversation repository and service layers without changing endpoint contracts.

Likely files:

- New repository/service modules under `llm-orchestrator/src/`
- `llm-orchestrator/src/main.py`
- `llm-orchestrator/src/conversation_manager.py` (adapter reuse or extraction)
- `llm-orchestrator/tests/unit/test_conversation_manager.py`
- `llm-orchestrator/tests/integration/test_query.py`
- `llm-orchestrator/tests/integration/test_conversation.py`

Design notes:

- Preserve existing behavior while removing direct global dict coupling from handlers.
- Enforce ownership checks at service/repository boundary.

Verification:

- Existing conversation behavior remains intact for same-user flows.
- Cross-user access attempts are denied with non-enumerating response semantics.

Merge criteria:

- Route handlers use service/repository interfaces, not direct `ConversationManager` calls.

### PR C: DynamoDB Persistence

Goal:

- Add DynamoDB repository implementation and switchable backend wiring.

Likely files:

- New DynamoDB repository module under `llm-orchestrator/src/`
- `llm-orchestrator/src/main.py`
- `llm-orchestrator/requirements.txt` (if additional JWT crypto libs are needed)
- `llm-orchestrator/tests/unit/` and `tests/integration/` updates

Design notes:

- Keep in-memory fallback for local development when DynamoDB config is absent.
- Use token-derived user ID partitioning for ownership isolation.

Verification:

- Conversations persist across process restart when DynamoDB backend is enabled.
- User A cannot load User B conversation IDs.

Merge criteria:

- Repo backend selected via env config.
- Integration coverage includes persistence and ownership checks.

### PR D: User-Scoped Conversation Listing + Contract Polish

Goal:

- Add user conversation listing endpoint and finalize API contract/docs.

Likely files:

- `llm-orchestrator/src/main.py`
- `llm-orchestrator/src/models.py`
- `docs/api_specification.md`
- `chat-ui/src/services/orchestrator.ts` (bearer header contract only)

Design notes:

- Keep request/response shapes simple and explainable for capstone handoff.
- Avoid adding user identity fields to request payloads.

Verification:

- List endpoint returns only conversations owned by current token user.
- Pagination behavior deterministic if added.

Merge criteria:

- Docs and tests align with implemented auth + persistence behavior.

## Security Decisions

1. Protected endpoints trust identity only from verified Bearer JWT.
2. Request body/query parameters must not carry authoritative user identity.
3. Conversation ownership is enforced server-side for all read/write operations.
4. Use non-revealing not-found semantics for cross-user conversation access.
5. Runtime auth bypass via `DEV_MODE` is removed to enforce real-flow validation.

## Config and Environment (Plan-Level)

Planned additions in orchestrator env config:

1. Cognito issuer and audience/client config.
2. Token use expectation (`access` vs `id`) configuration.
3. DynamoDB table name and region.
4. Optional local Dynamo endpoint override for development.

Planned removals from orchestrator auth behavior:

1. `DEV_MODE` authentication bypass in startup and request auth dependency.
2. Documentation that suggests bypassing protected endpoint auth in local runtime.

## Infra Handoff

Expected infra support requests during this effort:

1. Cognito user pool / app client details and token validation parameters.
2. DynamoDB table provisioning for conversation persistence.
3. Runtime env variable injection for orchestrator service.
4. IAM permissions for DynamoDB read/write access.

## Completed Work (Reference)

### Observability Workstream (Completed)

1. PR1: Observability foundation helpers and tests.
2. PR2: Request lifecycle telemetry and request ID propagation.
3. PR3: QueryRouter lifecycle telemetry.
4. PR4: Bedrock/RAG/MCP boundary telemetry.
5. PR5: Telemetry schema hardening.

These remain implemented and should be preserved while auth/persistence changes are introduced.

## Review Cadence

1. Update this document at least once per PR merge or scope change.
2. Keep active sections concise and execution-focused.
3. Move out-of-scope ideas to `docs/plans/future_orchestrator_roadmap.md`.
