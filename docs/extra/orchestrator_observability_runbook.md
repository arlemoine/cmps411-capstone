# Orchestrator Observability Runbook (Slow Query Triage)

## Purpose

Use this runbook to answer one question quickly:

"Why was this query slow?"

Target outcome: diagnose the dominant latency source in under 5 minutes using one `request_id`.

## Scope

This runbook is for `POST /api/query` in the LLM Orchestrator.

It uses existing structured observability events and metric payloads emitted by:

- `orchestrator.query.request.started`
- `orchestrator.query.request.completed`
- `orchestrator.query.duration_ms`
- `orchestrator.query.router.completed`
- `orchestrator.query.router.iteration.dispatch.slow`
- `orchestrator.query.router.iteration.dispatch.error`
- `orchestrator.bedrock.converse.completed`
- `orchestrator.bedrock.duration_ms`
- `orchestrator.bedrock.retry_count`
- `orchestrator.bedrock.tokens_total`
- `orchestrator.rag.retrieve.completed`
- `orchestrator.rag.duration_ms`
- `orchestrator.mcp.call_tool.completed`
- `orchestrator.mcp.duration_ms`

## Prerequisites

1. Orchestrator running with observability enabled:

```bash
OBS_LOG_TARGET=container+response
```

2. Query requests include `X-Request-ID` so one request can be isolated.

3. You can read orchestrator logs:

```bash
cd infra/docker
docker compose logs -f orchestrator
```

## 5-Minute Workflow

1. Capture or choose a `request_id`.
2. Pull all observability lines for that `request_id`.
3. Confirm total time from `orchestrator.query.request.completed`.
4. Check `orchestrator.query.router.completed` for iteration count and tool mix.
5. Compare service durations:

- Bedrock: `orchestrator.bedrock.duration_ms`
- RAG: `orchestrator.rag.duration_ms`
- MCP: `orchestrator.mcp.duration_ms`

6. Classify root cause and record one-line summary.

Root-cause template:

`request_id=<id>: total=<ms>, dominant_stage=<bedrock|rag|mcp|router>, reason=<throttle|high_iterations|slow_dispatch|upstream_error|normal_variance>`

## Local Triage Commands (Docker Logs)

Set your request id:

```bash
REQ_ID=req-debug-001
```

Show all observability lines for this request id:

```bash
cd infra/docker
docker compose logs orchestrator --since=30m | grep '"request_id":"'"$REQ_ID"'"'
```

If `jq` is available, extract key fields for faster reading:

```bash
cd infra/docker
docker compose logs orchestrator --since=30m \
  | grep '"request_id":"'"$REQ_ID"'"' \
  | jq -c 'select(.event? or ._aws?) | {
      event,
      metric: (if ._aws then (to_entries[] | select(.key|test("^orchestrator\\.")) | .key) else null end),
      stage,
      status,
      duration_ms,
      stop_reason,
      retry_count,
      tool_name,
      error_class,
      iteration_count,
      tool_dispatch_count_total,
      rag_call_count,
      mcp_call_count,
      request_id,
      conversation_id
    }'
```

## CloudWatch Logs Insights (If Mirroring Enabled)

Use these queries when `OBS_LOG_TARGET=cloudwatch` or `container+cloudwatch` and logs are in CloudWatch.

Replace `REQ_ID_HERE` before running.

All lines for one request:

```sql
fields @timestamp, @message
| filter @message like /"request_id":"REQ_ID_HERE"/
| sort @timestamp asc
| limit 200
```

Key events and durations:

```sql
fields @timestamp, event, stage, status, duration_ms, error_class, stop_reason, retry_count, tool_name
| filter @message like /"request_id":"REQ_ID_HERE"/
| parse @message '"event":"*"' as event
| parse @message '"stage":"*"' as stage
| parse @message '"status":"*"' as status
| parse @message '"duration_ms":*,' as duration_ms
| parse @message '"error_class":"*"' as error_class
| parse @message '"stop_reason":"*"' as stop_reason
| parse @message '"retry_count":*,' as retry_count
| parse @message '"tool_name":"*"' as tool_name
| sort @timestamp asc
| limit 200
```

## How to Interpret Results

### Step 1: Confirm total request latency

Find event `orchestrator.query.request.completed`.

- If `duration_ms` is low, issue is likely perceived latency outside orchestrator.
- If `duration_ms` is high, continue.

### Step 2: Check router summary

Find event `orchestrator.query.router.completed`.

- High `iteration_count` means the tool-use loop itself drove latency.
- High `tool_dispatch_count_total` means many tool calls.
- Non-success `status` or populated `error_class` points to failure path.

### Step 3: Find dominant service stage

Compare per-call duration metrics/events:

- Bedrock slow when `orchestrator.bedrock.duration_ms` dominates.
- RAG slow when `orchestrator.rag.duration_ms` dominates.
- MCP slow when `orchestrator.mcp.duration_ms` dominates.

### Step 4: Explain cause

Use this mapping:

- `retry_count > 0` on Bedrock: throttling/backoff contributed.
- `orchestrator.query.router.iteration.dispatch.slow`: tool dispatch delay.
- `error_class` set on completion events: error path latency.
- `iteration_count` high with no errors: normal multi-turn orchestration cost.

## Testing Workflow (Recommended)

Create deterministic request ids during manual testing:

```bash
REQ_ID=req-latency-$(date +%s)
curl -sS -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: ${API_KEY}" \
  -H "X-Request-ID: ${REQ_ID}" \
  -d '{"query":"Summarize diabetes treatment options"}'
```

Immediately run the local triage commands using the same `REQ_ID`.

## Known Good Signals

A complete, diagnosable request should have all of the following:

1. `orchestrator.query.request.started`
2. `orchestrator.query.request.completed`
3. `orchestrator.query.duration_ms`
4. `orchestrator.query.router.completed`
5. At least one relevant service boundary event/metric when tools were used.

If any expected signal is missing, document the gap as an observability bug.

## Team Definition of Done for Slow Query Diagnosis

The observability workflow is considered complete when a teammate can:

1. Pick a single `request_id` from testing.
2. Run one log query sequence.
3. Identify dominant latency source and reason.
4. Write a one-line root cause summary.
5. Do all of the above in under 5 minutes.
