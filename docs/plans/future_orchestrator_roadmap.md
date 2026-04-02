# Future Orchestrator Roadmap

## Purpose

This roadmap captures deferred orchestrator work that is not in the current 1-2 week execution focus.
The active implementation ledger remains `docs/plans/orchestrator_pr_plans.md`.

## Deferred Themes

### 1. Streaming Query Responses

Goal:

- Support streaming response delivery for improved chat responsiveness.

Potential scope:

- SSE endpoint for query streaming.
- Tool activity status events (tool start/complete) with non-sensitive payloads.
- Backward compatibility with existing non-streaming endpoint.

Entry criteria:

- Authenticated session and persistent conversation work is merged and stable.

### 2. Extended Audit Logging

Goal:

- Expand request/result auditing for healthcare compliance and diagnostics.

Potential scope:

- Consistent audit event schema across success and failure paths.
- Append-only storage strategy and retention policy guidance.
- Role-safe payload design that avoids unnecessary PHI exposure in standard logs.

Entry criteria:

- Current auth and ownership enforcement behavior is finalized.

### 3. Document Upload Workflow

Goal:

- Add an orchestrator endpoint for controlled document ingestion into the RAG pipeline.

Potential scope:

- Upload endpoint and file validation constraints.
- Storage handoff to S3-based ingestion path.
- Basic status response and ingestion tracking contract.

Entry criteria:

- Team alignment on ingestion ownership and supported file policy.

### 4. Permanent Source URL Hardening

Goal:

- Improve source-link stability and production readiness for citations.

Potential scope:

- CloudFront-backed source URL strategy.
- Compatibility behavior when CloudFront config is unavailable.
- Test coverage for URL generation behavior.

Entry criteria:

- Infra readiness for distribution and access controls.

## Prioritization Guidance

Suggested order after current focus lands:

1. Streaming responses.
2. Audit logging hardening.
3. Permanent source URL hardening.
4. Document upload workflow.

## Notes

1. Keep this file for deferred roadmap only.
2. Do not duplicate near-term execution details from `docs/plans/orchestrator_pr_plans.md`.
3. Promote items from this roadmap into active planning only when they enter implementation scope.
