# Orchestrator PR Plans

## Purpose

This file is the persistent ledger for LLM Orchestrator PR planning.
Use it as the source of truth across sessions.

## Usage

1. Add new planned PRs under "Planned PRs".
2. Move completed PRs to "Completed PRs".
3. Keep scope limited to llm-orchestrator unless explicitly expanded.
4. For cross-cutting work, list infra asks under "Infra Handoff" instead of editing infra files from this plan.

## Active Plan (March 22, 2026)

### Current Focus

- Preserve container+response observability as the default for rapid iteration and frontend-visible diagnostics.
- Keep telemetry scope focused on `POST /api/query` latency and error causality.
- PR5 is merged. Current implementation focus is PR6 (operational handoff + team triage workflow).

### PR5: Telemetry Schema Hardening

- Standardize minimal telemetry fields shared by endpoint, router, and service-stage events.
- Require `request_id`, `conversation_id` (when available), `stage`, `status`, `duration_ms`, and `error_class` (if any).
- Ensure all failure paths include stage attribution.
- Next execution slice:
  - Add explicit schema assertions in service/unit tests for required fields.
  - Normalize stage naming values and ensure one completion outcome per service call.
  - Verify token metrics and usage-presence signaling remain low-cardinality.
- Implementation status (working branch):
  - Added explicit `stage` attribution for `/api/query` request lifecycle telemetry (`query.request`) in start/completion events and duration metric dimensions.
  - Added schema assertions in orchestrator observability tests for required completion fields (`stage`, `status`, `duration_ms`, and `error_class` on error paths) across Bedrock, RAG, MCP, QueryRouter, and `/api/query` integration coverage.
  - Added integration coverage for `/api/query` 502 path to verify completion telemetry contains stage attribution and error class.
  - Expanded `/api/query` integration error-path coverage to include `BedrockServiceError`, `RAGServiceError`, `MCPServiceError`, and `QueryRouterError`, all asserting stage-attributed completion telemetry.
  - Added Bedrock token metric cardinality assertions ensuring dimensions remain low-cardinality (`stage`, `direction`) while `usage_present` and `model_id` remain fields.
  - Verification evidence: `python -m pytest --tb=short -q` in `llm-orchestrator` passed (`171 passed`).

### PR6: Infra Handoff Document

- Goal:
  - Make slow-query diagnosis repeatable in testing: any teammate should answer "why was this query slow?" in under 5 minutes using one `request_id`.
- Deliverables:
  - Add a dedicated runbook with a strict 5-minute triage flow and root-cause template.
  - Add local (`docker compose logs`) and CloudWatch Logs Insights query examples for `request_id` filtering.
  - Document interpretation guidance for request, router, and service-stage telemetry (Bedrock/RAG/MCP).
  - Document rollback/disable toggles and env behavior (`OBS_LOG_TARGET`).
  - Cross-link runbook from orchestrator component docs for discoverability.
- Verification:
  - Dry run on at least 3 known slow test queries and capture one-line root cause summary for each.
  - Confirm a teammate unfamiliar with implementation can follow runbook without code changes.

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

- PR3: API Query Workflow Telemetry (Merged PR #26)
  - Instrumented `QueryRouter` lifecycle summary telemetry for success/error outcomes.
  - Added dispatch-stage slow and error detail events with stage attribution.
  - Wired startup `ObservabilityConfig` into `QueryRouter` construction.
  - Added router telemetry unit coverage and startup wiring integration coverage.
  - Hardened async tests with class-level markers for strict-mode compatibility.

- PR4: External Boundary Telemetry (Merged PR #27)
  - Instrumented Bedrock, RAG, and MCP service boundaries for latency and error attribution.
  - Added Bedrock token and retry telemetry (`orchestrator.bedrock.tokens_total`, `orchestrator.bedrock.retry_count`).
  - Added completion events for service stages with success/error status and stage attribution.
  - Addressed review follow-ups: single completion outcome for unexpected stop reasons, safer DEV_MODE test isolation via monkeypatch, and token usage-presence signaling.
  - Validated full orchestrator suite in container after merge preparation.

- PR5: Telemetry Schema Hardening (Merged)
  - Standardized required completion telemetry fields across endpoint/router/service boundaries.
  - Added explicit stage attribution and error-class assertions in observability tests.
  - Expanded integration error-path coverage for `/api/query` completion telemetry.

## Infra Handoff

- Required ECS env vars (1 total):
  - `OBS_LOG_TARGET` — Single routing mode for observability writes.
    - `off`: disable structured observability events and metrics.
    - `container`: write structured observability logs to container stdout only.
    - `cloudwatch`: write structured observability logs to stdout and mirror to CloudWatch via existing ECS logging.
    - `container+cloudwatch`: same behavior as `cloudwatch`, explicit dual-target naming for team clarity.
    - `container+response`: container stdout plus include captured raw events in `/api/query` response `debug_observability`.
    - `cloudwatch+response`: stdout + CloudWatch mirror plus response debug payload.
    - `container+cloudwatch+response`: full mirror plus response debug payload.
- Hardcoded values (current implementation):
  - Metrics namespace: `HealthcareAI/Orchestrator` (app-specific, not environment-specific).
  - Sample rate: `1.0` (100%; currently fixed).
- Optional IAM permissions:
  - `OBS_LOG_TARGET=container` or `container+response`: none beyond container log collection.
  - `OBS_LOG_TARGET=cloudwatch`, `container+cloudwatch`, `cloudwatch+response`, or `container+cloudwatch+response`: use existing ECS/CloudWatch log delivery path; no direct CloudWatch Metrics API calls required.
- Verification steps:
  - Local verification (all non-`off` targets): confirm JSON log events with `event=orchestrator.query.request.started` and `event=orchestrator.query.request.completed`.
  - Local verification (all non-`off` targets): confirm structured metric payload includes `orchestrator.query.duration_ms`.
  - Mirror verification (`cloudwatch` or `container+cloudwatch`): confirm the same JSON payloads appear in CloudWatch log streams.
- Rollback toggles:
  - Set `OBS_LOG_TARGET=off` to disable observability emission.
  - Set `OBS_LOG_TARGET=container` to keep container rapid-iteration visibility while disabling CloudWatch mirror.
  - Use non-`+response` modes to disable response debug payloads while keeping log emission.

## Alignment Checkpoint (March 20, 2026)

- Planning and docs use a local-first model with optional CloudWatch mirror controlled by `OBS_LOG_TARGET`.
- Observability scope is intentionally focused on `POST /api/query` latency and error causality.
