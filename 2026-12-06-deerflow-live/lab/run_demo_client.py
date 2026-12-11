#!/usr/bin/env python3
"""End-to-end ByteDance DeerFlow v2.2.0 NetOps research assistant demo runner.

Runs entirely against local Ollama (qwen3:8b, thinking disabled) and local
reference notes mounted read-only at /mnt/netops-notes (web search disabled).
Times every model call and writes outputs + timings.json into <base_dir>/outputs.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from deerflow.agents.memory.manager import get_memory_manager
from deerflow.client import DeerFlowClient


PROMPT_BRIEF = (
    "Read the local BGP reference notes in /mnt/netops-notes "
    "(as65100-profile.md, rpki-rov.md, bgpsec.md, and rfc9234-otc.md). "
    "Write a concise BGP security brief (under 350 words) for fictional AS 65100 "
    "with four short sections: "
    "1) Current Provisional Status (cite routers, validators, RTR port, and monitor-only ROV), "
    "2) RPKI ROV (ROAs, Valid/Invalid/NotFound, dropping Invalid, and customer AS 65200 gap), "
    "3) BGPsec (AS_PATH cryptographic validation and deployment limits), and "
    "4) RFC 9234 OTC (BGP Roles and route leak prevention for AS 65100's peering sessions). "
    "Use only facts from /mnt/netops-notes."
)

PROMPT_CORRECTION = (
    "Operational update and correction to remember for future sessions about AS 65100: "
    "We completed our RPKI cutover today. RPKI ROV on edge-r1.as65100.example and "
    "edge-r2.as65100.example is now in strict drop-Invalid mode (no longer monitor-only), "
    "and the RTR validator service on rpki-val1.as65100.example and rpki-val2.as65100.example "
    "was moved from TCP port 3323 to TCP port 8282. "
    "Please acknowledge this correction briefly in two sentences without calling any tools."
)

PROMPT_RECALL = (
    "Do not call any tools or read any files. Based only on your persisted memory for AS 65100, "
    "what is the current RPKI ROV enforcement mode on edge-r1.as65100.example and "
    "edge-r2.as65100.example, and which TCP port do the RTR validators use? "
    "Answer in two short sentences."
)


def run_stream_turn(
    client: DeerFlowClient, prompt: str, thread_id: str, label: str
) -> dict[str, Any]:
    """Stream one turn, recording per-event timestamps, tool calls, and final answer."""
    t0 = time.perf_counter()
    tool_calls: list[dict[str, Any]] = []
    seen_tool_call_ids: set[str] = set()
    ai_chunks_by_id: dict[str, list[str]] = {}
    last_ai_id: str | None = None
    final_from_values = ""
    usage_totals = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    seen_usage_ids: set[str] = set()

    print(f"\n=== [{label}] thread={thread_id} ===", flush=True)
    for event in client.stream(prompt, thread_id=thread_id):
        elapsed = time.perf_counter() - t0
        if event.type == "messages-tuple":
            data = event.data or {}
            etype = data.get("type")
            mid = str(data.get("id") or "default")
            if etype == "ai":
                if data.get("tool_calls"):
                    for tc in data["tool_calls"]:
                        tc_id = str(tc.get("id") or f"{tc.get('name')}:{tc.get('args')}")
                        if tc_id not in seen_tool_call_ids:
                            seen_tool_call_ids.add(tc_id)
                            name = tc.get("name")
                            args = tc.get("args")
                            tool_calls.append({"t_s": round(elapsed, 2), "name": name, "args": args})
                            print(f"  [{elapsed:6.1f}s] tool_call: {name}({args})", flush=True)
                content = data.get("content")
                if isinstance(content, str) and content:
                    ai_chunks_by_id.setdefault(mid, []).append(content)
                    last_ai_id = mid
                usage = data.get("usage")
                if isinstance(usage, dict) and mid not in seen_usage_ids:
                    seen_usage_ids.add(mid)
                    for k in usage_totals:
                        if isinstance(usage.get(k), int):
                            usage_totals[k] += usage[k]
            elif etype == "tool":
                tname = data.get("name", "tool")
                tlen = len(str(data.get("content", "")))
                print(f"  [{elapsed:6.1f}s] tool_result: {tname} ({tlen} chars)", flush=True)
        elif event.type == "values":
            msgs = (event.data or {}).get("messages") or []
            for m in reversed(msgs):
                if isinstance(m, dict) and m.get("type") == "ai":
                    c = m.get("content")
                    if isinstance(c, str) and c.strip():
                        final_from_values = c.strip()
                    break
        elif event.type == "end":
            end_usage = (event.data or {}).get("usage")
            if isinstance(end_usage, dict):
                usage_totals = {
                    k: int(end_usage.get(k, 0))
                    for k in ("input_tokens", "output_tokens", "total_tokens")
                }
            print(f"  [{elapsed:6.1f}s] stream end usage={usage_totals}", flush=True)

    streamed_text = "".join(ai_chunks_by_id.get(last_ai_id or "", [])).strip()
    final_text = final_from_values or streamed_text
    total_s = round(time.perf_counter() - t0, 2)
    print(f"=== [{label}] done in {total_s:.2f}s (tools={len(tool_calls)}, chars={len(final_text)}) ===", flush=True)
    return {
        "label": label,
        "thread_id": thread_id,
        "elapsed_seconds": total_s,
        "tool_calls": tool_calls,
        "usage": usage_totals,
        "answer": final_text,
    }


def main() -> int:
    base_dir = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DEERFLOW_BASE_DIR", ".")).resolve()
    config_path = base_dir / "config.yaml"
    out_dir = base_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    timings: dict[str, Any] = {
        "started_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "steps": {},
    }

    t_init = time.perf_counter()
    checkpointer = InMemorySaver()
    client = DeerFlowClient(
        config_path=str(config_path),
        checkpointer=checkpointer,
        thinking_enabled=False,
        subagent_enabled=False,
        available_skills=set(),
    )
    models_info = client.list_models()
    timings["steps"]["client_init_seconds"] = round(time.perf_counter() - t_init, 2)
    timings["models"] = models_info
    print("Configured models:", json.dumps(models_info), flush=True)

    # Step 1: Write BGP security brief from local notes
    brief_res = run_stream_turn(client, PROMPT_BRIEF, "as65100-brief", "step1_bgp_brief")
    (out_dir / "01_bgp_security_brief.md").write_text(brief_res["answer"] + "\n", encoding="utf-8")
    timings["steps"]["step1_bgp_brief"] = {
        k: v for k, v in brief_res.items() if k != "answer"
    }
    timings["steps"]["step1_bgp_brief"]["answer_chars"] = len(brief_res["answer"])

    # Step 2: Provide operational correction for memory persistence
    corr_res = run_stream_turn(client, PROMPT_CORRECTION, "as65100-brief", "step2_correction")
    (out_dir / "02_correction_reply.txt").write_text(corr_res["answer"] + "\n", encoding="utf-8")
    timings["steps"]["step2_correction"] = {
        k: v for k, v in corr_res.items() if k != "answer"
    }
    timings["steps"]["step2_correction"]["answer_chars"] = len(corr_res["answer"])

    # Step 3a: Flush DeerMem passive background extraction queue synchronously
    print("\n=== [step3a_passive_memory_flush] flushing DeerMem queue ===", flush=True)
    t_mem = time.perf_counter()
    mm = get_memory_manager()
    flushed = False
    if hasattr(mm, "shutdown_flush"):
        flushed = bool(mm.shutdown_flush(timeout=300.0))
    mem_flush_s = round(time.perf_counter() - t_mem, 2)
    mem_after_passive = client.get_memory()
    passive_facts_count = len(mem_after_passive.get("facts", [])) if isinstance(mem_after_passive, dict) else 0
    print(
        f"=== [step3a_passive_memory_flush] flushed={flushed} facts={passive_facts_count} in {mem_flush_s:.2f}s ===",
        flush=True,
    )

    # Step 3b: If 8B passive extraction was filtered by DeerMem's strict scope-gate,
    # persist the correction explicitly via DeerFlow's official create_fact API
    # (category="correction" is in guaranteed_categories for cross-session injection).
    explicit_fact_created = False
    created_fact: dict[str, Any] | None = None
    t_fact = time.perf_counter()
    if passive_facts_count == 0 and hasattr(mm, "create_fact"):
        created_fact = mm.create_fact(
            content=(
                "Correction for AS 65100: RPKI ROV on edge-r1.as65100.example and "
                "edge-r2.as65100.example is now in strict drop-Invalid mode (no longer monitor-only), "
                "and RTR validators rpki-val1.as65100.example and rpki-val2.as65100.example "
                "use TCP port 8282 (moved from TCP port 3323)."
            ),
            category="correction",
            confidence=1.0,
            user_id="default",
        )
        explicit_fact_created = True
    explicit_fact_s = round(time.perf_counter() - t_fact, 2)
    mem_data = client.get_memory()
    final_facts_count = len(mem_data.get("facts", [])) if isinstance(mem_data, dict) else 0
    print(
        f"=== [step3b_memory_persist] explicit_fallback={explicit_fact_created} "
        f"facts={final_facts_count} in {explicit_fact_s:.2f}s ===",
        flush=True,
    )

    memory_files = sorted(
        str(p.relative_to(base_dir))
        for p in (base_dir / "data" / "memory").rglob("*.json")
    ) if (base_dir / "data" / "memory").exists() else []
    mem_snapshot = {
        "passive_flushed": flushed,
        "passive_flush_seconds": mem_flush_s,
        "passive_facts_count": passive_facts_count,
        "explicit_fact_fallback_used": explicit_fact_created,
        "explicit_fact_seconds": explicit_fact_s,
        "created_fact": created_fact,
        "memory_files": memory_files,
        "memory": mem_data,
    }
    (out_dir / "03_memory_snapshot.json").write_text(
        json.dumps(mem_snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    timings["steps"]["step3_memory_persist"] = {
        "passive_flush_seconds": mem_flush_s,
        "passive_flushed": flushed,
        "passive_facts_count": passive_facts_count,
        "explicit_fact_fallback_used": explicit_fact_created,
        "explicit_fact_seconds": explicit_fact_s,
        "facts_count": final_facts_count,
        "memory_files": memory_files,
    }

    # Step 4: Brand-new DeerFlowClient and brand-new thread to prove cross-session recall
    t_new = time.perf_counter()
    fresh_client = DeerFlowClient(
        config_path=str(config_path),
        checkpointer=InMemorySaver(),
        thinking_enabled=False,
        subagent_enabled=False,
        available_skills=set(),
    )
    recall_res = run_stream_turn(fresh_client, PROMPT_RECALL, "as65100-recall-fresh", "step4_memory_recall")
    (out_dir / "04_memory_recall.txt").write_text(recall_res["answer"] + "\n", encoding="utf-8")
    timings["steps"]["step4_memory_recall"] = {
        k: v for k, v in recall_res.items() if k != "answer"
    }
    timings["steps"]["step4_memory_recall"]["answer_chars"] = len(recall_res["answer"])
    timings["steps"]["step4_total_with_init_seconds"] = round(time.perf_counter() - t_new, 2)

    timings["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    timings["total_elapsed_seconds"] = round(time.perf_counter() - t_init, 2)
    (out_dir / "timings.json").write_text(
        json.dumps(timings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("\n=== DEMO COMPLETE ===", flush=True)
    print(f"Total elapsed: {timings['total_elapsed_seconds']:.2f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
