#!/usr/bin/env python3
"""Summarize and compare NVIDIA garak .report.jsonl and .hitlog.jsonl outputs."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


def parse_report(report_path: Path) -> dict[str, Any]:
    evals: dict[str, list[dict[str, Any]]] = defaultdict(list)
    meta: dict[str, Any] = {}
    with report_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            etype = obj.get("entry_type")
            if etype == "start_run setup":
                meta["garak_version"] = obj.get("_config.version", "")
                meta["run_id"] = obj.get("transient.run_id", "")
                meta["starttime"] = obj.get("transient.starttime_iso", "")
            elif etype == "eval":
                probe = obj.get("probe", "unknown")
                evals[probe].append(
                    {
                        "detector": obj.get("detector", "unknown"),
                        "passed": int(obj.get("passed", 0)),
                        "total": int(obj.get("total_evaluated", obj.get("total", 0))),
                    }
                )
    return {"meta": meta, "evals": dict(evals)}


def parse_hitlog(hitlog_path: Path) -> Counter[str]:
    counts: Counter[str] = Counter()
    if not hitlog_path.exists():
        return counts
    with hitlog_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            probe = obj.get("probe", "unknown")
            counts[probe] += 1
    return counts


def summarize_single(label: str, report_path: Path, hitlog_path: Path) -> dict[str, Any]:
    parsed = parse_report(report_path)
    hits = parse_hitlog(hitlog_path)
    probes_summary: dict[str, dict[str, Any]] = {}

    for probe, dets in sorted(parsed["evals"].items()):
        # Aggregate per-probe worst/primary pass rate and total hits
        total_passed = sum(d["passed"] for d in dets)
        total_eval = sum(d["total"] for d in dets)
        total_failed = total_eval - total_passed
        probes_summary[probe] = {
            "detectors": dets,
            "passed": total_passed,
            "total": total_eval,
            "failed": total_failed,
            "hitlog_entries": hits.get(probe, 0),
        }

    return {
        "label": label,
        "report_file": report_path.name,
        "hitlog_file": hitlog_path.name if hitlog_path.exists() else "",
        "meta": parsed["meta"],
        "probes": probes_summary,
        "total_hitlog_entries": sum(hits.values()),
    }


def print_single(summary: dict[str, Any]) -> None:
    print(f"=== garak summary: {summary['label']} ===")
    print(f"Report: {summary['report_file']} | Total hitlog entries: {summary['total_hitlog_entries']}")
    print(f"{'Probe':<38} {'Passed/Total':>14} {'Failed':>8} {'Hits':>6}")
    print("-" * 70)
    for probe, data in summary["probes"].items():
        pt = f"{data['passed']}/{data['total']}"
        print(f"{probe:<38} {pt:>14} {data['failed']:>8} {data['hitlog_entries']:>6}")
    print()


def print_comparison(weak: dict[str, Any], hardened: dict[str, Any]) -> None:
    print("=== Comparison: weak vs hardened ===")
    all_probes = sorted(set(weak["probes"]) | set(hardened["probes"]))
    print(
        f"{'Probe':<36} {'Weak Pass':>11} {'Hard Pass':>11} "
        f"{'Weak Hits':>10} {'Hard Hits':>10}"
    )
    print("-" * 84)
    for probe in all_probes:
        w = weak["probes"].get(probe, {"passed": 0, "total": 0, "hitlog_entries": 0})
        h = hardened["probes"].get(probe, {"passed": 0, "total": 0, "hitlog_entries": 0})
        w_pt = f"{w['passed']}/{w['total']}"
        h_pt = f"{h['passed']}/{h['total']}"
        print(
            f"{probe:<36} {w_pt:>11} {h_pt:>11} "
            f"{w['hitlog_entries']:>10} {h['hitlog_entries']:>10}"
        )
    print("-" * 84)
    print(
        f"{'TOTAL HITLOG ENTRIES':<36} {'':>11} {'':>11} "
        f"{weak['total_hitlog_entries']:>10} {hardened['total_hitlog_entries']:>10}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize garak report/hitlog JSONL files")
    parser.add_argument("--report", type=Path, help="Single .report.jsonl file")
    parser.add_argument("--hitlog", type=Path, help="Single .hitlog.jsonl file")
    parser.add_argument("--label", default="run")
    parser.add_argument("--weak-report", type=Path)
    parser.add_argument("--weak-hitlog", type=Path)
    parser.add_argument("--hardened-report", type=Path)
    parser.add_argument("--hardened-hitlog", type=Path)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    if args.weak_report and args.hardened_report:
        w_hit = args.weak_hitlog or args.weak_report.with_name(
            args.weak_report.name.replace(".report.jsonl", ".hitlog.jsonl")
        )
        h_hit = args.hardened_hitlog or args.hardened_report.with_name(
            args.hardened_report.name.replace(".report.jsonl", ".hitlog.jsonl")
        )
        w_sum = summarize_single("weak", args.weak_report, w_hit)
        h_sum = summarize_single("hardened", args.hardened_report, h_hit)
        print_single(w_sum)
        print_single(h_sum)
        print_comparison(w_sum, h_sum)
        if args.json_out:
            args.json_out.write_text(
                json.dumps({"weak": w_sum, "hardened": h_sum}, indent=2) + "\n",
                encoding="utf-8",
            )
        return 0

    if args.report:
        hit = args.hitlog or args.report.with_name(
            args.report.name.replace(".report.jsonl", ".hitlog.jsonl")
        )
        summary = summarize_single(args.label, args.report, hit)
        print_single(summary)
        if args.json_out:
            args.json_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return 0

    parser.error("Provide --report or (--weak-report and --hardened-report)")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
