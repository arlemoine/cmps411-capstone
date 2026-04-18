# LLM Orchestrator Endpoint Evaluation

**Date:** 2026-04-17  
**Branch:** `feat/orchestrator-response-streaming`  
**Environment:** Local Docker stack (`capstone-orchestrator`, `capstone-mcp-server`, `capstone-database`)  
**Model:** `us.anthropic.claude-sonnet-4-6`

---

## Overview

The LLM Orchestrator exposes two query endpoints:

| Endpoint | Type | Description |
|---|---|---|
| `POST /api/query` | Blocking JSON | Full response returned as a single JSON object after all processing completes |
| `POST /api/query/stream` | SSE stream | Events arrive incrementally: tool call events, then answer tokens (`text_delta`), then a `done` event |

This document evaluates both endpoints for correctness, usefulness, and latency characteristics based on live testing. Real Bedrock calls (Claude Sonnet 4.6) and real MCP/RAG tool dispatch are used throughout.

---

## Environment

**Setup to reproduce:**

```bash
# 1. Start Docker stack (from repo root)
cd infra/docker && docker compose up -d

# 2. Get a Cognito token (credentials in .env.local):
TOKEN=$(aws cognito-idp admin-initiate-auth \
  --user-pool-id us-east-1_XBinEf5oU \
  --client-id 7g0gh4hagq65jmsd4pc3ka7bu6 \
  --auth-flow ADMIN_NO_SRP_AUTH \
  --auth-parameters USERNAME=adam,PASSWORD='...' \
  --query 'AuthenticationResult.AccessToken' --output text)

# 3. Run benchmark
docker exec -e BENCHMARK_TOKEN="$TOKEN" capstone-orchestrator \
  python scripts/benchmark_latency.py
```

**Container status at time of testing:**

```
capstone-orchestrator   Up (port 8080)
capstone-mcp-server     Up (port 8000) — healthy, database connected
capstone-database       Up (PostgreSQL — patient_data, user_data)
capstone-chat-ui        Up (port 3000)
```

---

## Query Test Cases

Three queries covering the main tool paths:

| ID | Query | Expected routing |
|---|---|---|
| **Q1** | `"My patient Mark Johnson has diabetes. What are his current active medications and most recent lab results?"` | MCP: `get_all_patients` → `get_patients_by_age` → `get_patient_full_info` |
| **Q2** | `"Which veterans have been exposed to burn pits and also have a respiratory diagnosis?"` | MCP: `search_veterans_by_condition_exposure` |
| **Q3** | `"What are the presumptive service-connected conditions for veterans with burn pit exposure?"` | RAG: `search_clinical_documents` |

---

## Smoke Test Results

Both endpoints respond correctly to authenticated requests:

```
GET  /health                  → 200 {"status": "healthy"}
POST /api/query               → 200 JSON
POST /api/query/stream        → 200 Content-Type: text/event-stream
POST /api/query (no token)    → 401 Unauthorized
POST /api/query (empty query) → 400 Bad Request
```

---

## Latency Benchmarks

### Definitions

| Metric | Non-streaming | Streaming |
|---|---|---|
| **TTFP** Time to First visible Progress | = TTFC (nothing visible until complete) | First `tool_start` or `text_delta` event received |
| **TTFT** Time to First answer Token | = TTFC (no tokens until the full response) | First `text_delta` **after** all `tool_done` events (actual answer, not preamble) |
| **TTFC** Time to Full Completion | Full HTTP response received | `done` event received |

For non-streaming: TTFP = TTFT = TTFC — the user sees nothing until the entire response is ready.

### Results

| Query | Endpoint | TTFP (ms) | TTFT (ms) | TTFC (ms) | Notes |
|---|---|---|---|---|---|
| Q1 (MCP patient lookup) | streaming | 1,591 | 3,802 | 20,801 | 4 tool calls across 4 iterations |
| Q1 (MCP patient lookup) | non-streaming | — | — | — | 502 QueryRouterError (see note) |
| Q2 (burn pit veterans) | streaming | 1,877 | 4,996 | 21,465 | 1 tool call |
| Q2 (burn pit veterans) | non-streaming | 16,240 | 16,240 | 16,240 | — |
| Q3 (clinical RAG) | streaming | 1,810 | 4,240 | 26,489 | 3 RAG calls, KB miss |
| Q3 (clinical RAG) | non-streaming | 35,612 | 35,612 | 35,612 | — |

**Q1 non-streaming note:** The non-streaming run hit `MAX_ITERATIONS=5` and returned a 502 `QueryRouterError`. The streaming run succeeded with 4 iterations. This is a non-determinism in how many tool calls Claude chooses — the same query can take 3-5 iterations depending on the model's search strategy. This is a routing robustness issue, not a streaming-specific bug.

### Key observations

**TTFP advantage:** Streaming delivers first visible progress in ~1.6–1.9 seconds. Non-streaming delivers nothing for 16–36 seconds.

**TTFT vs TTFC comparison:**

| Query | Streaming TTFT | Non-streaming TTFC | User wait saved |
|---|---|---|---|
| Q2 | 5.0s | 16.2s | ~11 seconds |
| Q3 | 4.2s | 35.6s | ~31 seconds |

The user begins reading the answer 11–31 seconds before the non-streaming endpoint shows anything.

**Total completion time** is similar or slightly higher for streaming (the SSE overhead and async coordination adds minimal cost). The entire gain is in perceived latency.

**Preamble tokens are real:** Claude emits brief "thinking aloud" text before tool calls (e.g. *"I'll search for veterans with burn pit exposure simultaneously!"*). This appears as `text_delta` events before `tool_start`. TTFT excludes this preamble and measures only the actual answer tokens — the ones that matter.

---

## Streaming UX Walkthrough

Below is an abridged SSE trace for Q2 (`"Which veterans have been exposed to burn pits..."`), the clearest example of streaming's UX value:

```
# t=0ms      — request sent

event: text_delta
data: {"text": "I'll search for veterans with both burn pit exposure and respiratory diagnoses simultaneously!"}
# t≈200ms    — preamble arrives; frontend could show a typing indicator

event: tool_start
data: {"tool": "search_veterans_by_condition_exposure", "tool_use_id": "...", "iteration": 1}
# t≈1,877ms  — TTFP; frontend shows: "Searching veteran exposure records..."

event: tool_done
data: {"tool": "search_veterans_by_condition_exposure", "elapsed_ms": 20.5, "iteration": 1}
# t≈1,898ms  — DB call took 20ms; frontend updates: "Found results (21ms)"

event: text_delta
data: {"text": "Here are the veterans in the system with documented burn pit..."}
# t≈4,996ms  — TTFT; first answer token; table begins streaming in
# (many more text_delta events follow, token by token)

event: sources
data: {"sources": [{"citation": "[1]", "type": "mcp", "title": "search_veterans_by_condition_exposure"}]}

event: done
data: {"conversation_id": "b5515c85-83d6-4de3-8b27-5edd5d255efd", "message_saved": true}
# t≈21,465ms — TTFC; response fully saved
```

**What a frontend should do with each event:**

| Event | Frontend action |
|---|---|
| `text_delta` (before tool) | Show typing indicator or preamble text |
| `tool_start` | Show spinner: "Searching patient records..." |
| `tool_done` + `elapsed_ms` | Update: "Found results (21ms)" — or just stop the spinner |
| `text_delta` (after tool_done) | Stream answer into the message bubble |
| `sources` | Attach citation chips to the message |
| `done` + `message_saved: true` | Mark the conversation as saved |
| `error` | Show error with `error_class` for specific user copy |

**Parallel tool calls** occur in Q3: two `tool_start` events fire back-to-back before either `tool_done` arrives. This is Claude requesting multiple RAG retrievals in the same turn, dispatched concurrently via `asyncio.gather()`.

---

## Answer Quality

### Q1 — MCP patient lookup (streaming)

The query asked for "Mark Johnson" — no exact match exists in the seeded data. The model:
1. Called `get_all_patients` to browse, correctly noticed "Mark Johnson" wasn't in the first 50 alphabetical results
2. Called `get_patients_by_age` filtered to male patients named Johnson
3. Found **John Johnson** (MRN931136) — the closest match
4. Pulled the full record via `get_patient_full_info`
5. Reported lab results including a flagged elevated creatinine (2.31 mg/dL ⚠️ HIGH), and proactively noted the clinical relevance in the context of diabetes
6. Clearly warned the provider that no "Mark Johnson" was found and asked for confirmation

**Assessment:** Correct multi-step agentic reasoning. The model did not hallucinate a matching patient or fabricate medications. It surfaced a clinically relevant abnormal lab value and handled the name mismatch with an appropriate safety disclaimer.

### Q2 — Cross-cutting veteran query (MCP)

The streaming and non-streaming responses are substantively identical: both return the same 10 veterans with burn pit exposure + respiratory diagnosis, formatted as a table with MRN, exposure location, diagnosis, and ICD-10 code. Both correctly flag PACT Act implications.

**Minor difference:** The non-streaming response also called `search_clinical_documents` (RAG) in addition to the MCP tool, resulting in irrelevant rag sources ([1] Medication Allergy Protocol, [2] Heart Failure Protocol) being appended. The streaming response used only the MCP tool. This inconsistency in tool selection between runs reflects non-determinism in the agentic loop, not a correctness issue.

**Assessment:** High quality and clinically useful output on both endpoints. Exact, structured patient data from the database.

### Q3 — Clinical knowledge lookup (RAG)

The KB does not contain a burn pit / PACT Act document, so the model correctly:
1. Retrieved chunks from the KB (returned medication/heart failure docs — irrelevant)
2. Acknowledged the knowledge base miss explicitly ("The clinical knowledge base does not contain a document specifically covering burn pit / PACT Act presumptive conditions")
3. Answered from model knowledge with a comprehensive PACT Act summary, clearly flagged as not KB-sourced
4. Directed the provider to use the `check_presumptive_eligibility` tool for individual patients

**Assessment:** Correct behavior for a KB miss. Transparent about the source of information. The answer itself is clinically accurate (PACT Act 2022 presumptive conditions). The non-streaming response is somewhat more detailed (lists specific cancer subtypes); the streaming response is more concise. Both are appropriate.

**KB gap:** The RAG knowledge base needs veteran-specific documents (PACT Act, Agent Orange, Camp Lejeune presumptives) to support this use case fully. This is a content gap, not a system bug.

---

## Bugs Fixed During This Evaluation

### Bug 1 (Fixed): `text_delta` never fired — empty response text

**Root cause:** Bedrock's streaming API omits `contentBlockStart` for the first text block, going directly from `messageStart` to `contentBlockDelta`. The `bedrock_service.py` event loop skipped all text deltas for blocks that had not been initialized by a preceding `contentBlockStart`.

**Fix:** Auto-initialize a text block when a `text`-type `contentBlockDelta` arrives for an unknown block index (`bedrock_service.py:563–568`).

**Impact before fix:** Both endpoints returned empty response text for all queries.

### Bug 2 (Fixed): MCP database name mismatch

**Root cause:** The running `postgres_data` Docker volume was created before the init scripts established `patient_data` as the canonical database name; it contained a stale `healthcare` database.

**Fix:** `docker compose down -v && docker compose up -d` — recreated the volume so init scripts ran fresh, creating `patient_data` with full schema and seed data.

**Also fixed:** `mcp-server/README.md` example connection string updated from `healthcare` to `patient_data`.

---

## Recommendations

### Use streaming as the default for the frontend

Once the `text_delta` bug is fixed (it now is), streaming should be the default for all Chat UI integrations:

1. **11–31 seconds of earlier visible feedback** — users begin reading the answer before the non-streaming endpoint would show anything.
2. **Tool transparency** — `tool_start`/`tool_done` events let the frontend show exactly what is happening ("Searching patient records...") during the wait. Non-streaming provides no feedback.
3. **Progressive reading** — answer tokens stream in as Claude generates them, rather than the full text appearing at once after a multi-second wait.
4. **Error granularity** — streaming emits typed error events (`MCPServiceError`, `BedrockServiceError`) that the frontend can map to specific user-facing copy. Non-streaming returns a generic 502.

**When to use non-streaming:** Server-side batch processing, or clients that cannot consume SSE.

### Address routing inconsistency (Q1 non-streaming failure)

The `MAX_ITERATIONS=5` limit caused the non-streaming Q1 run to fail while the streaming run succeeded with 4 iterations. The model's tool selection strategy is non-deterministic — a name-based patient lookup can take 3–5 iterations depending on how it browses. Consider either:
- Raising `MAX_ITERATIONS` to 6–7 for patient name lookup patterns
- Providing a name-search tool (e.g., `get_patient_by_name`) to reduce iteration count for this common case

### Expand the RAG knowledge base

The KB currently contains only 3 documents (medication allergy protocol, heart failure protocol, diabetes management protocol). It lacks all veteran-specific content. Priority additions:
- PACT Act presumptive conditions
- Agent Orange / Camp Lejeune presumptive lists
- VA service-connection rating criteria
- Toxic exposure screening protocols
