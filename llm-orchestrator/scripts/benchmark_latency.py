"""
Latency benchmark for POST /api/query and POST /api/query/stream.

Run inside the orchestrator container:
    docker exec -e BENCHMARK_TOKEN="<token>" capstone-orchestrator \
        python scripts/benchmark_latency.py

Metrics
-------
TTFP  Time to First visible Progress
      streaming:     first tool_start OR text_delta event (preamble counts)
      non-streaming: = TTFC (nothing arrives until complete)

TTFT  Time to First answer Token
      streaming:     first text_delta AFTER the last tool_done event
                     (preamble before tool calls is excluded)
                     For queries with no tool calls, all text_delta events count.
      non-streaming: = TTFC

TTFC  Time to Full Completion
      streaming:     done event received
      non-streaming: full HTTP response received
"""

import json
import os
import sys
import time

import httpx

BASE_URL = "http://localhost:8080"
TOKEN = os.environ.get("BENCHMARK_TOKEN", "")

QUERIES = [
    {
        "id": "Q1",
        "label": "Patient lookup (MCP)",
        "text": (
            "My patient Mark Johnson has diabetes. "
            "What are his current active medications and most recent lab results?"
        ),
    },
    {
        "id": "Q2",
        "label": "Cross-cutting veteran query (MCP)",
        "text": (
            "Which veterans in the system have been exposed to burn pits "
            "and also have a respiratory diagnosis?"
        ),
    },
    {
        "id": "Q3",
        "label": "Clinical knowledge lookup (RAG)",
        "text": (
            "What are the presumptive service-connected conditions "
            "for veterans with burn pit exposure?"
        ),
    },
]


def _parse_sse_chunk(raw: bytes) -> list[dict]:
    """Parse raw SSE bytes into a list of {type, data} dicts."""
    events = []
    text = raw.decode(errors="replace")
    for block in text.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        evt: dict = {}
        for line in block.split("\n"):
            if line.startswith("event: "):
                evt["type"] = line[7:].strip()
            elif line.startswith("data: "):
                try:
                    evt["data"] = json.loads(line[6:].strip())
                except json.JSONDecodeError:
                    pass
        if "type" in evt:
            events.append(evt)
    return events


def measure_streaming(query_text: str) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TOKEN}",
    }
    payload = {"query": query_text}

    ttfp_ms: float | None = None
    ttft_ms: float | None = None
    ttfc_ms: float | None = None

    all_events: list[dict] = []
    last_tool_done_time: float | None = None
    seen_tool_done = False
    full_text = ""
    sources: list = []
    buffer = b""

    t_start = time.perf_counter()

    with httpx.Client(timeout=120.0) as client:
        with client.stream("POST", f"{BASE_URL}/api/query/stream", headers=headers, json=payload) as r:
            if r.status_code != 200:
                return {"error": f"HTTP {r.status_code}", "status_code": r.status_code}

            for chunk in r.iter_bytes():
                now = time.perf_counter()
                buffer += chunk
                # parse complete SSE blocks (terminated by \n\n)
                while b"\n\n" in buffer:
                    block, buffer = buffer.split(b"\n\n", 1)
                    for evt in _parse_sse_chunk(block + b"\n\n"):
                        all_events.append(evt)
                        etype = evt.get("type")

                        if etype in ("tool_start", "text_delta") and ttfp_ms is None:
                            ttfp_ms = (now - t_start) * 1000

                        if etype == "tool_done":
                            seen_tool_done = True
                            last_tool_done_time = now

                        if etype == "text_delta":
                            text_chunk = evt.get("data", {}).get("text", "")
                            full_text += text_chunk
                            # TTFT = first text_delta after last tool_done
                            # (or any text_delta if no tools were called)
                            if ttft_ms is None and (not seen_tool_done or last_tool_done_time is not None):
                                # Only record TTFT once we're past all tool calls
                                # If no tool_done seen yet: this is preamble, skip
                                if not seen_tool_done:
                                    pass  # preamble before tools — not the answer
                                else:
                                    ttft_ms = (now - t_start) * 1000

                        if etype == "sources":
                            sources = evt.get("data", {}).get("sources", [])

                        if etype == "done":
                            ttfc_ms = (now - t_start) * 1000

    # Edge case: query with no tool calls — all text_delta events are the answer.
    # Re-scan events to find first text_delta if TTFT was never set.
    if ttft_ms is None and not seen_tool_done:
        for evt in all_events:
            if evt.get("type") == "text_delta":
                # We can't recover the exact timestamp post-hoc, so use TTFP as lower bound.
                # This means TTFT = TTFP for pure-RAG single-turn queries with no preamble.
                ttft_ms = ttfp_ms
                break

    return {
        "ttfp_ms": round(ttfp_ms, 1) if ttfp_ms is not None else None,
        "ttft_ms": round(ttft_ms, 1) if ttft_ms is not None else None,
        "ttfc_ms": round(ttfc_ms, 1) if ttfc_ms is not None else None,
        "full_text": full_text,
        "sources": sources,
        "events": [(e["type"], e.get("data", {})) for e in all_events],
    }


def measure_non_streaming(query_text: str) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TOKEN}",
    }
    payload = {"query": query_text}

    t_start = time.perf_counter()
    with httpx.Client(timeout=120.0) as client:
        r = client.post(f"{BASE_URL}/api/query", headers=headers, json=payload)
    t_end = time.perf_counter()

    ttfc_ms = round((t_end - t_start) * 1000, 1)

    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}: {r.text[:200]}", "status_code": r.status_code}

    body = r.json()
    return {
        "ttfp_ms": ttfc_ms,  # nothing visible until complete
        "ttft_ms": ttfc_ms,
        "ttfc_ms": ttfc_ms,
        "full_text": body.get("response", ""),
        "sources": body.get("sources", []),
    }


def _fmt(val: float | None) -> str:
    return f"{val:>8.0f}" if val is not None else "       —"


def main():
    if not TOKEN:
        print("ERROR: BENCHMARK_TOKEN env var not set.")
        print("Run: docker exec -e BENCHMARK_TOKEN='<token>' capstone-orchestrator python scripts/benchmark_latency.py")
        sys.exit(1)

    results: list[dict] = []

    print("\nRunning benchmarks — 3 queries × 2 endpoints (this takes ~1-2 min)...\n")

    for q in QUERIES:
        print(f"  [{q['id']}] {q['label']}")
        print(f"        streaming...", end=" ", flush=True)
        s_result = measure_streaming(q["text"])
        if "error" in s_result:
            print(f"FAILED: {s_result['error']}")
        else:
            print(f"TTFT={s_result['ttft_ms']}ms  TTFC={s_result['ttfc_ms']}ms")

        print(f"        non-streaming...", end=" ", flush=True)
        ns_result = measure_non_streaming(q["text"])
        if "error" in ns_result:
            print(f"FAILED: {ns_result['error']}")
        else:
            print(f"TTFC={ns_result['ttfc_ms']}ms")

        results.append({"query": q, "streaming": s_result, "non_streaming": ns_result})

    # ── Latency table ──────────────────────────────────────────────
    print("\n" + "=" * 78)
    print("LATENCY BENCHMARKS")
    print("=" * 78)
    print(f"{'Query':<6}  {'Endpoint':<14}  {'TTFP (ms)':>9}  {'TTFT (ms)':>9}  {'TTFC (ms)':>9}")
    print("-" * 56)
    for r in results:
        qid = r["query"]["id"]
        s = r["streaming"]
        ns = r["non_streaming"]
        if "error" not in s:
            print(f"{qid:<6}  {'streaming':<14}  {_fmt(s['ttfp_ms'])}  {_fmt(s['ttft_ms'])}  {_fmt(s['ttfc_ms'])}")
        else:
            print(f"{qid:<6}  {'streaming':<14}  {'ERROR: ' + s['error']}")
        if "error" not in ns:
            print(f"{qid:<6}  {'non-streaming':<14}  {_fmt(ns['ttfp_ms'])}  {_fmt(ns['ttft_ms'])}  {_fmt(ns['ttfc_ms'])}")
        else:
            print(f"{qid:<6}  {'non-streaming':<14}  {'ERROR: ' + ns['error']}")
    print()
    print("TTFP = Time to First visible Progress")
    print("TTFT = Time to First answer Token (streaming: after last tool_done; non-streaming: = TTFC)")
    print("TTFC = Time to Full Completion")
    print("Non-streaming TTFP = TTFT = TTFC (nothing visible until the full response arrives)")

    # ── Event log (streaming) ──────────────────────────────────────
    print("\n" + "=" * 78)
    print("STREAMING EVENT LOGS")
    print("=" * 78)
    for r in results:
        q = r["query"]
        s = r["streaming"]
        if "error" in s:
            continue
        print(f"\n[{q['id']}] {q['label']}")
        print(f"  Query: {q['text'][:80]}...")
        print()
        for etype, edata in s.get("events", []):
            if etype == "text_delta":
                print(f"  text_delta    {repr(edata.get('text', ''))[:60]}")
            elif etype == "tool_start":
                print(f"  tool_start    tool={edata.get('tool')}  iteration={edata.get('iteration')}")
            elif etype == "tool_done":
                print(f"  tool_done     tool={edata.get('tool')}  elapsed_ms={edata.get('elapsed_ms')}")
            elif etype == "sources":
                print(f"  sources       count={len(edata.get('sources', []))}")
            elif etype == "done":
                print(f"  done          conversation_id={edata.get('conversation_id')}  message_saved={edata.get('message_saved')}")
            elif etype == "error":
                print(f"  error         {edata.get('error_class')}: {edata.get('error')}")

    # ── Full responses ─────────────────────────────────────────────
    print("\n" + "=" * 78)
    print("FULL RESPONSES")
    print("=" * 78)
    for r in results:
        q = r["query"]
        print(f"\n[{q['id']}] {q['label']}")
        print(f"Query: {q['text']}")
        print()

        s = r["streaming"]
        ns = r["non_streaming"]

        print("--- STREAMING RESPONSE ---")
        if "error" in s:
            print(f"ERROR: {s['error']}")
        else:
            print(s["full_text"] or "(empty)")
            if s["sources"]:
                print(f"\nSources ({len(s['sources'])}):")
                for src in s["sources"]:
                    print(f"  [{src.get('citation')}] {src.get('type')} — {src.get('title')}")

        print("\n--- NON-STREAMING RESPONSE ---")
        if "error" in ns:
            print(f"ERROR: {ns['error']}")
        else:
            print(ns["full_text"] or "(empty)")
            if ns["sources"]:
                print(f"\nSources ({len(ns['sources'])}):")
                for src in ns["sources"]:
                    print(f"  [{src.get('citation')}] {src.get('type')} — {src.get('title')}")

        print()


if __name__ == "__main__":
    main()
