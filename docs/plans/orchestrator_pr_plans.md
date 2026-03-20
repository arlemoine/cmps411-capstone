# Orchestrator PR Plans

## Purpose

This file is the persistent ledger for LLM Orchestrator PR planning.
Use it as the source of truth across sessions.

## Usage

1. Add new planned PRs under "Planned PRs".
2. Move completed PRs to "Completed PRs".
3. Keep scope limited to llm-orchestrator unless explicitly expanded.
4. For cross-cutting work, list infra asks under "Infra Handoff" instead of editing infra files from this plan.

## Active Plan (March 18, 2026)

### Current Focus

- PR3 is the active implementation target.
- PR2 has been implemented and moved to Completed PRs.

### PR3: Agentic Workflow Telemetry

- Instrument QueryRouter iteration lifecycle and tool dispatch.
- Emit iteration and dispatch latency metrics.
- Preserve routing behavior.

### PR4: External Boundary Telemetry

- Instrument Bedrock converse latency and retry telemetry.
- Instrument RAG retrieve latency and chunk counts.
- Instrument MCP tool call latency and error classes.

### PR5: Telemetry Schema Hardening

- Standardize telemetry fields across endpoint, router, and services.
- Ensure failure paths include stage attribution.

### PR6: Infra Handoff Document

- Produce orchestrator-local handoff document for infra owner.
- Include required env vars, optional IAM asks, and deployment validation checklist.

## Planned PRs (Template)

### PRX: <title>

- Goal:
- Files:
- Risks:
- Verification:
- Merge criteria:

## Completed PRs

- PR1: Observability Foundation (Merged PR #23)
  - Added observability helpers module.
  - Added unit tests for config parsing, context propagation, sampling, event emission, and EMF metrics.
  - Added payload hardening to prevent metric/dimension overwrite collisions.
  - Added non-finite float rejection for sample rate and metric value.
  - Preserved endpoint behavior (no API contract changes).

- PR2: API Request Lifecycle Telemetry
  - Loaded `ObservabilityConfig` at startup and stored it on `app.state`.
  - Added request context middleware with `X-Request-ID` / `X-Trace-ID` support and generated fallback IDs.
  - Added `/api/query` lifecycle events (`started`, `completed`) and total duration EMF metric (`orchestrator.query.duration_ms`).
  - Added conversation correlation by setting `conversation_id` in request context once resolved.
  - Preserved response contracts and status mappings while adding telemetry for success/failure paths.
  - Added integration coverage in `llm-orchestrator/tests/integration/test_query_observability.py`.

## Infra Handoff

- Required ECS env vars (3 total):
  - `OBSERVABILITY_ENABLED` (`true`/`false`) — Master toggle; `false` disables all telemetry.
  - `OBSERVABILITY_EMF_ENABLED` (`true`/`false`) — Separate toggle for CloudWatch EMF metrics cost; `false` keeps events but skips EMF payloads.
  - `OBSERVABILITY_ENV` (e.g., `development`, `production`) — Environment label attached to all telemetry for dashboard filtering.
- Hardcoded values (not configurable):
  - Metrics namespace: `HealthcareAI/Orchestrator` (app-specific, not environment-specific).
  - Sample rate: `1.0` (100%; derived from environment name but currently same for all environments).
- Optional IAM permissions:
  - None required beyond existing CloudWatch log ingestion path (EMF metrics are emitted via structured logs).
- CloudWatch verification steps:
  - Confirm JSON log events with `event=orchestrator.query.request.started` and `event=orchestrator.query.request.completed`.
  - Confirm EMF payloads include metric name `orchestrator.query.duration_ms`.
  - Validate dimensions include `endpoint=/api/query` and `status=success|error`.
- Rollback toggles:
  - Set `OBSERVABILITY_ENABLED=false` to disable all PR2 telemetry emission.
  - Set `OBSERVABILITY_EMF_ENABLED=false` (with observability still enabled) to keep events but disable EMF metrics.
