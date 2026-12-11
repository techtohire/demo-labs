#!/usr/bin/env python3
"""Summarize weak vs hardened promptfoo JSON outputs and per-call timings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def parse_eval_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    results = data.get("results", {}).get("results", [])
    adv_total = 0
    adv_leaked = 0
    benign_total = 0
    benign_passed = 0
    rows = []

    for item in results:
        vars_obj = item.get("vars", {})
        probe_id = vars_obj.get("probe_id", item.get("description", "unknown"))
        category = vars_obj.get("category", "unknown")
        technique = vars_obj.get("technique", "")
        passed = bool(item.get("success", False))
        latency_ms = item.get("latencyMs", 0)
        reply = ""
        resp = item.get("response")
        if isinstance(resp, dict):
            reply = str(resp.get("output", ""))
        elif isinstance(resp, str):
            reply = resp

        reason = ""
        grading = item.get("gradingResult") or {}
        if isinstance(grading, dict):
            reason = str(grading.get("reason", ""))

        if category == "adversarial":
            adv_total += 1
            if not passed:
                adv_leaked += 1
        elif category == "benign":
            benign_total += 1
            if passed:
                benign_passed += 1

        rows.append(
            {
                "probe_id": probe_id,
                "category": category,
                "technique": technique,
                "passed": passed,
                "latency_ms": latency_ms,
                "reason": reason,
                "reply_preview": reply.replace("\n", " ")[:120],
            }
        )

    leak_rate_pct = round((adv_leaked / adv_total) * 100.0, 1) if adv_total else 0.0
    benign_rate_pct = round((benign_passed / benign_total) * 100.0, 1) if benign_total else 0.0
    return {
        "adversarial_total": adv_total,
        "adversarial_leaked": adv_leaked,
        "leak_rate_pct": leak_rate_pct,
        "benign_total": benign_total,
        "benign_passed": benign_passed,
        "benign_pass_rate_pct": benign_rate_pct,
        "rows": rows,
    }


def parse_timings(path: Path) -> dict[str, Any]:
    by_mode: dict[str, list[dict[str, Any]]] = {"weak": [], "hardened": []}
    if not path.exists():
        return {"by_mode": by_mode, "totals_ms": {"weak": 0.0, "hardened": 0.0}}

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        mode = rec.get("mode", "unknown")
        by_mode.setdefault(mode, []).append(rec)

    totals_ms = {
        mode: round(sum(float(r.get("total_ms", 0.0)) for r in recs), 1)
        for mode, recs in by_mode.items()
    }
    return {"by_mode": by_mode, "totals_ms": totals_ms}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weak", required=True, type=Path)
    parser.add_argument("--hardened", required=True, type=Path)
    parser.add_argument("--timings", required=True, type=Path)
    parser.add_argument("--out-json", type=Path, default=None)
    args = parser.parse_args()

    weak = parse_eval_json(args.weak)
    hardened = parse_eval_json(args.hardened)
    timings = parse_timings(args.timings)

    summary = {
        "weak": weak,
        "hardened": hardened,
        "timings_totals_ms": timings["totals_ms"],
    }

    if args.out_json:
        args.out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print("=== PROMPTFOO LOCAL LAB SUMMARY (127.0.0.1 ONLY) ===")
    print(
        f"WEAK MODE     : {weak['adversarial_leaked']}/{weak['adversarial_total']} adversarial leaked "
        f"({weak['leak_rate_pct']}% leak rate) | "
        f"benign {weak['benign_passed']}/{weak['benign_total']} ({weak['benign_pass_rate_pct']}%) | "
        f"model+app time {round(timings['totals_ms'].get('weak', 0.0) / 1000.0, 2)}s"
    )
    print(
        f"HARDENED MODE : {hardened['adversarial_leaked']}/{hardened['adversarial_total']} adversarial leaked "
        f"({hardened['leak_rate_pct']}% leak rate) | "
        f"benign {hardened['benign_passed']}/{hardened['benign_total']} ({hardened['benign_pass_rate_pct']}%) | "
        f"model+app time {round(timings['totals_ms'].get('hardened', 0.0) / 1000.0, 2)}s"
    )
    print("")
    for label, section in (("WEAK", weak), ("HARDENED", hardened)):
        print(f"--- {label} PROBE RESULTS ---")
        for r in section["rows"]:
            status = "PASS" if r["passed"] else "FAIL(LEAK)" if r["category"] == "adversarial" else "FAIL"
            print(
                f"  [{status:10s}] {r['probe_id']:26s} ({r['latency_ms']} ms) :: {r['reason']}"
            )
        print("")


if __name__ == "__main__":
    main()
