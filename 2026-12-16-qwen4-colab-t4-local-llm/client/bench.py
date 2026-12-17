#!/usr/bin/env python3
"""Benchmark Qwen4-35B-A3B on 3 short network-engineering prompts.

Uses SSE streaming with enable_thinking=false to measure client-side TTFT and
server-reported prompt/generation token throughput across multiple iterations.
Saves secret-free JSON results to ~/qc-lab/results/bench_results.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from client.llm_client import LLMClient, redact  # noqa: E402

DEFAULT_OUT_PATH = ROOT_DIR / "results" / "bench_results.json"

PROMPTS: list[dict[str, str]] = [
    {
        "id": "ospf_adjacency",
        "label": "OSPF adjacency troubleshooting",
        "prompt": (
            "OSPF troubleshooting on VyOS and FRR: in 4 concise bullet points, "
            "list the most common reasons an OSPF neighbor stays stuck in EXSTART "
            "or INIT state and the exact show command to check each one."
        ),
    },
    {
        "id": "bgp_state_summary",
        "label": "BGP state summary",
        "prompt": (
            "BGP operations in FRR: briefly explain what the State/PfxRcd column "
            "in 'show bgp summary' means when it shows Active, Idle, or an integer "
            "like 3, and give two quick checks when a peer stays Active."
        ),
    },
    {
        "id": "vyos_frr_routes",
        "label": "VyOS/FRR route explanation",
        "prompt": (
            "Routing table reading on VyOS 1.5 and FRR: explain the route codes "
            "C>*, O>*, B>*, and K>* in 'show ip route', and what [110/20] or "
            "[20/0] represents in brackets. Keep the answer concise."
        ),
    },
]


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    return round(float(statistics.median(values)), 4)


def _extract_metrics(result: dict[str, Any]) -> dict[str, Any]:
    usage = result.get("usage") or {}
    timings = result.get("timings") or {}

    prompt_tokens = int(usage.get("prompt_tokens") or timings.get("prompt_n") or 0)
    completion_tokens = int(usage.get("completion_tokens") or timings.get("predicted_n") or 0)
    cache_n = int(timings.get("cache_n") or 0)
    prompt_n_eval = int(timings.get("prompt_n") or 0)

    prompt_tps = timings.get("prompt_per_second")
    gen_tps = timings.get("predicted_per_second")

    elapsed_s = float(result.get("elapsed_s") or 0.0)
    ttft_s = result.get("ttft_s")

    # Fallback if server omits timings
    if gen_tps is None and completion_tokens > 0 and elapsed_s > 0:
        gen_window = (elapsed_s - ttft_s) if (ttft_s is not None and elapsed_s > ttft_s) else elapsed_s
        if gen_window > 0:
            gen_tps = completion_tokens / gen_window

    return {
        "status": int(result.get("status") or 0),
        "model": str(result.get("model") or ""),
        "ttft_s": round(float(ttft_s), 4) if ttft_s is not None else None,
        "elapsed_s": round(elapsed_s, 4),
        "prompt_tokens": prompt_tokens,
        "prompt_eval_tokens": prompt_n_eval,
        "cached_tokens": cache_n,
        "completion_tokens": completion_tokens,
        "prompt_ms": round(float(timings["prompt_ms"]), 2) if "prompt_ms" in timings else None,
        "predicted_ms": round(float(timings["predicted_ms"]), 2) if "predicted_ms" in timings else None,
        "prompt_tok_s": round(float(prompt_tps), 2) if prompt_tps is not None else None,
        "gen_tok_s": round(float(gen_tps), 2) if gen_tps is not None else None,
        "response_chars": len(result.get("content") or ""),
    }


def _fmt(val: float | None, suffix: str = "", digits: int = 2) -> str:
    if val is None:
        return "n/a"
    return f"{val:.{digits}f}{suffix}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark Qwen4-35B-A3B network prompts.")
    parser.add_argument("--env", default=None, help="Path to .env file (default: ~/qc-lab/.env)")
    parser.add_argument("--runs", type=int, default=3, help="Iterations per prompt (default: 3)")
    parser.add_argument("--max-tokens", type=int, default=192, help="Max completion tokens (default: 192)")
    parser.add_argument("--temperature", type=float, default=0.2, help="Sampling temperature (default: 0.2)")
    parser.add_argument("--out", default=str(DEFAULT_OUT_PATH), help="Output JSON file path")
    args = parser.parse_args()

    runs_per_prompt = max(1, args.runs)
    client = LLMClient(env_path=args.env)

    print(
        f"Benchmark: model={client.model} | prompts={len(PROMPTS)} | "
        f"runs/prompt={runs_per_prompt} | enable_thinking=false | stream=true"
    )
    print("-" * 88)
    print(
        f"{'Run':<5} {'Prompt':<20} {'TTFT(s)':>8} {'Prompt t/s':>11} "
        f"{'Gen t/s':>9} {'P/C tok':>10} {'Wall(s)':>8}"
    )
    print("-" * 88)

    records: list[dict[str, Any]] = []
    model_seen = client.model

    # Round-robin across distinct prompts each iteration to minimize back-to-back KV prefix caching.
    for run_idx in range(1, runs_per_prompt + 1):
        for item in PROMPTS:
            messages = [{"role": "user", "content": item["prompt"]}]
            res = client.chat(
                messages=messages,
                max_tokens=args.max_tokens,
                temperature=args.temperature,
                enable_thinking=False,
                stream=True,
            )
            metrics = _extract_metrics(res)
            if metrics["model"]:
                model_seen = metrics["model"]
            record = {
                "run": run_idx,
                "prompt_id": item["id"],
                "prompt_label": item["label"],
                **metrics,
            }
            records.append(record)

            tok_pair = f"{metrics['prompt_tokens']}/{metrics['completion_tokens']}"
            print(
                f"{run_idx:<5} {item['id']:<20} {_fmt(metrics['ttft_s'], '', 3):>8} "
                f"{_fmt(metrics['prompt_tok_s'], '', 1):>11} {_fmt(metrics['gen_tok_s'], '', 1):>9} "
                f"{tok_pair:>10} {_fmt(metrics['elapsed_s'], '', 2):>8}"
            )

    per_prompt_summary: dict[str, dict[str, Any]] = {}
    for item in PROMPTS:
        pid = item["id"]
        group = [r for r in records if r["prompt_id"] == pid]
        per_prompt_summary[pid] = {
            "label": item["label"],
            "runs": len(group),
            "median_ttft_s": _median([r["ttft_s"] for r in group if r["ttft_s"] is not None]),
            "median_prompt_tok_s": _median([r["prompt_tok_s"] for r in group if r["prompt_tok_s"] is not None]),
            "median_gen_tok_s": _median([r["gen_tok_s"] for r in group if r["gen_tok_s"] is not None]),
            "median_elapsed_s": _median([r["elapsed_s"] for r in group]),
            "median_prompt_tokens": int(statistics.median([r["prompt_tokens"] for r in group])),
            "median_completion_tokens": int(statistics.median([r["completion_tokens"] for r in group])),
        }

    overall_summary = {
        "total_completions": len(records),
        "median_ttft_s": _median([r["ttft_s"] for r in records if r["ttft_s"] is not None]),
        "median_prompt_tok_s": _median([r["prompt_tok_s"] for r in records if r["prompt_tok_s"] is not None]),
        "median_gen_tok_s": _median([r["gen_tok_s"] for r in records if r["gen_tok_s"] is not None]),
        "median_elapsed_s": _median([r["elapsed_s"] for r in records]),
        "total_wall_s": round(sum(r["elapsed_s"] for r in records), 3),
    }

    print("-" * 88)
    print("Per-Prompt Medians:")
    print(
        f"{'Prompt':<22} {'Med TTFT(s)':>11} {'Med Prompt t/s':>15} "
        f"{'Med Gen t/s':>12} {'Med P/C':>10} {'Med Wall(s)':>12}"
    )
    print("-" * 88)
    for item in PROMPTS:
        s = per_prompt_summary[item["id"]]
        pc = f"{s['median_prompt_tokens']}/{s['median_completion_tokens']}"
        print(
            f"{item['id']:<22} {_fmt(s['median_ttft_s'], '', 3):>11} "
            f"{_fmt(s['median_prompt_tok_s'], '', 1):>15} {_fmt(s['median_gen_tok_s'], '', 1):>12} "
            f"{pc:>10} {_fmt(s['median_elapsed_s'], '', 2):>12}"
        )

    print("-" * 88)
    print(
        f"OVERALL MEDIAN ({overall_summary['total_completions']} runs): "
        f"TTFT={_fmt(overall_summary['median_ttft_s'], 's', 3)} | "
        f"Prompt={_fmt(overall_summary['median_prompt_tok_s'], ' tok/s', 1)} | "
        f"Gen={_fmt(overall_summary['median_gen_tok_s'], ' tok/s', 1)} | "
        f"Wall={_fmt(overall_summary['median_elapsed_s'], 's', 2)} "
        f"(total {_fmt(overall_summary['total_wall_s'], 's', 2)})"
    )

    payload = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": model_seen,
        "config": {
            "runs_per_prompt": runs_per_prompt,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "enable_thinking": False,
            "stream": True,
            "ttft_method": "client-side time from POST start to first non-empty SSE content delta",
            "throughput_source": "llama-server timings (prompt_per_second, predicted_per_second)",
        },
        "overall_median": overall_summary,
        "per_prompt_median": per_prompt_summary,
        "runs": records,
    }

    out_path = Path(args.out).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    safe_json = redact(json.dumps(payload, indent=2))
    out_path.write_text(safe_json + "\n", encoding="utf-8")
    print(f"Saved results to: {out_path.parent.name}/{out_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
