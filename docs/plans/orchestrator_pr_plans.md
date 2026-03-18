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

### PR1: Observability Foundation

- Add observability helpers module.
- Add unit tests for config parsing, context propagation, sampling, event emission, and EMF metrics.
- No endpoint behavior changes.

### PR2: API Request Lifecycle Telemetry

- Instrument /api/query request start and completion.
- Add request_id propagation and total latency metrics.
- Keep API response contracts unchanged.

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

- None yet.

## Infra Handoff (Template)

- Required ECS env vars:
- Optional IAM permissions:
- CloudWatch verification steps:
- Rollback toggles:
