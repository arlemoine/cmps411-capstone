# Orchestrator PR Plans

## Purpose

This document is the source of truth for active LLM Orchestrator planning.
It is optimized for cross-session continuity and near-term execution.

## Scope Rules

1. Keep implementation scope focused on `llm-orchestrator` unless explicitly expanded.
2. Treat this file as the active execution ledger for the next 1-2 weeks.
3. Move deferred work to `docs/plans/future_orchestrator_roadmap.md`.

## Active Focus (April 2026)

### Major Development Focus

All PRs A–H are complete and merged as of April 2026:

- **A–E**: JWT auth, PostgreSQL persistence, conversation management, doc refresh
- **F**: Delete conversation endpoint
- **G**: SSE streaming (`POST /api/query/stream`)
- **H**: Conversation title generation via `TitleService` (PR 61, Apr 24 2026)

Remaining backlog (see `docs/plans/future_orchestrator_roadmap.md`):

- CloudFront source URLs (blocked on Infra team)
- Audit logging (HIPAA access trail)
- KB upload endpoint

## Execution Plan (Incremental PR Sequence)

### PR A: JWT Auth Foundation ✅ MERGED

Cognito JWT verification, `UserPrincipal` from `sub` claim, JWKS validation.
Removed `DEV_MODE` bypass. Protected endpoints require Bearer access token; `/health` remains open.

### PR B: Repository Abstraction + In-Memory Adapter ✅ MERGED

`AbstractConversationRepository`, `ConversationService`, `InMemoryConversationRepository`.
Route handlers decoupled from global state; ownership enforcement at service boundary.

### PR C: PostgreSQL Persistence ✅ MERGED

`PostgresConversationRepository` backed by `user_data` DB. JIT user provisioning via `pg_advisory_xact_lock`.
Cognito `sub` → `user_identities` → internal UUID. `USER_DB_URL` required at startup. Sources stored in `messages.sources` JSONB.

### PR D: User-Scoped Conversation Listing + Contract Polish ✅ MERGED

`GET /api/conversations` returns all conversations for the authenticated user, sorted by `updated_at` DESC.
`ConversationSummary` + `ConversationListResponse` models. TypeScript client types added to API spec.

### PR E: Doc Refresh + Minor Contract Polish ✅ MERGED

Goal:

- Bring all documentation into sync with what has actually been implemented. Stale docs are a
  liability — engineers and Claude Code sessions use them as the source of truth. This PR also
  bundles two small contract fixes that are low cost and improve consistency.

Doc updates:

- **Authentication docs** (`docs/AUTHENTICATION_SETUP.md`, `docs/components/authentication_quickstart.md`):
  These still describe the pre-PR-A design. They reference the wrong token type, contain backend
  implementation instructions that are already done, and describe email as a stable identifier
  (which is no longer how the system works). Update to reflect what was actually built.
- **`llm-orchestrator/README.md` references**: The API spec links to `docs/components/llm_orchestrator.md`
  as the developer reference for the orchestrator, but that file is now `llm-orchestrator/README.md`.
  Update the link in the API spec and anywhere else it appears.
- **`docs/plans/orchestrator_pr_plans.md`**: Update active focus section after this PR lands.

Rate limit adjustment:

All endpoints currently share one rate limit bucket (20 requests/minute per user). Read-only
endpoints like "list conversations" and "get conversation history" are cheap database reads that
do not touch AI services. They should have a more generous limit so normal frontend page-load
behavior (sidebar load, conversation resume) does not eat into the quota for actual AI queries.
The query endpoint limit stays as-is; the read-only endpoints should be raised.

Datetime format consistency:

The API spec documents timestamps in `Z` format (e.g., `2026-03-15T10:00:00Z`), but the backend
serializes them with a `+00:00` offset. Both are correct but the inconsistency makes the spec
misleading and can cause test assertion failures. Normalize serialization to match the documented format.

Questions to consider:

- What wording changes are needed in the auth docs to be accurate without over-explaining
  implementation details that belong in the code?
- Are there any other doc pages that reference the old auth design or old token type?
- Should the rate limit adjustment be documented prominently in the API spec so the frontend
  team knows what to expect?

### Cleanup PR: Remove In-Memory Layer Artifacts ✅ MERGED

Removed all transitional infrastructure introduced in PRs B–C that was retained
for test-only use after PostgreSQL became the mandatory runtime backend.

- Deleted `conversation_manager.py` and `repositories/in_memory.py` (in-memory adapter
  and the `ConversationManager` it wrapped)
- Deleted `repositories/base.py` (`AbstractConversationRepository` ABC —
  one concrete implementation remaining, abstraction no longer warranted)
- Moved `ConversationNotFoundError` from `repositories/base.py` → `models.py`
  (domain exception, not storage-layer)
- Flattened `repositories/` subfolder — `postgres_conversation_repo.py` promoted to
  `src/` alongside `auth.py`, `models.py`, etc.
- Updated `test_query.py` to use the real `PostgresConversationRepository` instead of
  injecting a fresh in-memory store per test

### PR F: Delete Conversation Endpoint ✅ MERGED

Goal:

- Allow users to delete conversations they no longer need. This is a standard, expected feature
  of any chat application — users need the ability to manage their own history, and without it
  the interface feels incomplete. A sidebar full of old conversations with no way to clean them
  up is poor UX.

What it does:

- A user sends a delete request for a conversation they own.
- The conversation and all its messages are immediately and permanently removed.
- The user's conversation list updates to no longer include it.
- Requests for conversations that don't exist or belong to another user return a not-found
  response (same non-enumerating semantics used on the read endpoints).

How the frontend uses it:

The frontend sidebar needs a delete action (trash icon, swipe-to-delete, etc.) that calls this
endpoint, then removes the item from the local list. If the deleted conversation is currently
open, the frontend should navigate to a new or empty state.

Questions to consider:

- Are there any related records beyond messages that need to be cleaned up on delete?
- Should the API spec include a `DELETE` curl example in the testing section?

### PR G: Response Streaming ✅ MERGED

Goal:

- Deliver AI responses progressively as they are generated rather than waiting for the full
  response before returning anything to the user. This is the single biggest perceived-latency
  improvement available and is a standard expectation for modern chat UIs.

What it does:

- `POST /api/query/stream` — SSE endpoint; yields `tool_start`, `tool_done`, `text_delta`,
  `sources`, `done`, and `error` events.
- `text_delta` events carry incremental response text as tokens arrive from Bedrock.
- `tool_start` / `tool_done` events surface MCP and RAG activity so the UI can show
  progress while the AI is working.
- Messages are persisted only after the stream completes successfully — mirrors the
  non-streaming endpoint's pattern so a failed stream never saves a dangling user message.
- `POST /api/query` (non-streaming) is retained as a legacy fallback; the two endpoints
  share a single 20/min rate-limit bucket to prevent circumventing the cap by switching paths.
- Transport: SSE (`text/event-stream`) with `Cache-Control: no-cache` and
  `X-Accel-Buffering: no` (disables nginx buffering for real-time delivery).

How the frontend uses it:

The frontend consumes the SSE stream from `/api/query/stream`. The `done` event carries
`conversation_id` and `message_saved` so the frontend knows when to update the sidebar.

### PR H: Conversation Title Generation ✅ MERGED

Goal:

- Automatically assign a meaningful title to each conversation so that the sidebar shows
  something useful instead of a blank or truncated placeholder. Today `title` is always `null`
  and the frontend has to display a fallback. This PR makes titles a real, populated field.

What it does:

- When a new conversation starts and the first exchange completes, the backend generates a short
  descriptive title based on the content of that exchange.
- The title is stored on the conversation and returned in the conversation listing endpoint.
- The frontend sidebar can display real titles without additional effort.

How the frontend uses it:

The frontend loads `GET /api/conversations` to populate the sidebar. With this PR, the `title`
field will be a real string instead of `null`. The frontend's existing null-fallback logic can
be removed or kept as a safety net for older conversations (which will remain `null` permanently
— no backfill).

Key design question — when and how is the title generated:

Generating the title during the first query response is the wrong approach — that is when the
user is most impatient, and adding title generation latency compounds the worst moment in the
workflow. Two better options:

- **Async server-side:** The server generates the title in the background after the first query
  completes, without making the user wait. The title appears the next time the user loads their
  conversation list. No UX impact, but not immediately visible in the same session.
- **Client-triggered endpoint:** The frontend calls a dedicated title endpoint after receiving
  and displaying the first response, at a moment when the user is reading and latency is
  invisible. Gives the frontend control over timing.

Note on sequencing with PR G: Response streaming significantly simplifies the title generation
problem. With streaming, the user is already seeing content arrive token-by-token, which means
the backend has time to generate a title in parallel and can deliver it as a final event in the
stream — making the timing problem disappear. This is why PR H is planned after PR G.

Questions to consider:

- Which timing approach (async server-side vs. client-triggered endpoint) fits better with how
  the frontend team plans to build the sidebar? Does the streaming implementation from PR G
  change this answer?
- Should LLM-based summarization be used (e.g., "Patient 12345 blood pressure history"), or is
  a simpler rule-based approach sufficient?
- Should titles be user-editable after generation? If so, same PR or separate?

## Security Decisions

1. Protected endpoints trust identity only from verified Bearer JWT.
2. Request body/query parameters must not carry authoritative user identity.
3. Conversation ownership is enforced server-side for all read/write operations.
4. Use non-revealing not-found semantics for cross-user conversation access.

## Review Cadence

1. Update this document at least once per PR merge or scope change.
2. Keep active sections concise and execution-focused.
3. Move out-of-scope ideas to `docs/plans/future_orchestrator_roadmap.md`.
