#!/usr/bin/env python3
"""Compare iac-scanner (local qwen3:8b) and Checkov findings before and after fixes."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _checkov_failed(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        return list((data.get("results") or {}).get("failed_checks") or [])
    if isinstance(data, list):
        out: list[dict[str, Any]] = []
        for entry in data:
            if isinstance(entry, dict):
                out.extend((entry.get("results") or {}).get("failed_checks") or [])
        return out
    return []


def _checkov_passed_count(data: Any) -> int:
    if isinstance(data, dict):
        summary = data.get("summary") or {}
        if "passed" in summary:
            return int(summary["passed"])
        return len((data.get("results") or {}).get("passed_checks") or [])
    if isinstance(data, list):
        return sum(_checkov_passed_count(e) for e in data if isinstance(e, dict))
    return 0


def _sev_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for f in findings:
        sev = str(f.get("severity") or "unknown").lower()
        counts[sev] = counts.get(sev, 0) + 1
    return dict(sorted(counts.items()))


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: compare_results.py <out_dir>", file=sys.stderr)
        return 2

    out_dir = Path(sys.argv[1])
    initial_llm = _load_json(out_dir / "01-initial" / "scan-report.json")
    rescan_llm = _load_json(out_dir / "02-rescan" / "scan-report.json")
    risky_ckv_raw = _load_json(out_dir / "03-checkov" / "risky-checkov.json")
    fixed_ckv_raw = _load_json(out_dir / "03-checkov" / "fixed-checkov.json")
    timings = _load_json(out_dir / "timings.json")

    llm_before = initial_llm.get("findings") or []
    llm_after = rescan_llm.get("findings") or []

    ckv_before = _checkov_failed(risky_ckv_raw)
    ckv_after = _checkov_failed(fixed_ckv_raw)
    ckv_before_ids = {c.get("check_id") for c in ckv_before if c.get("check_id")}
    ckv_after_ids = {c.get("check_id") for c in ckv_after if c.get("check_id")}

    resolved_ckv = sorted(ckv_before_ids - ckv_after_ids)
    remaining_ckv = sorted(ckv_after_ids)
    new_ckv = sorted(ckv_after_ids - ckv_before_ids)

    # Core 4 intentional risks in Checkov IDs
    core_risks = {
        "open_ssh_22": ["CKV_AWS_24"],
        "public_s3_bucket": ["CKV_AWS_20", "CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56"],
        "unencrypted_ebs": ["CKV_AWS_3"],
        "wildcard_iam": ["CKV_AWS_62", "CKV_AWS_63", "CKV_AWS_355"],
    }
    core_status = {}
    for name, ids in core_risks.items():
        present_before = [cid for cid in ids if cid in ckv_before_ids]
        present_after = [cid for cid in ids if cid in ckv_after_ids]
        core_status[name] = {
            "failed_before": present_before,
            "failed_after": present_after,
            "resolved": bool(present_before) and not present_after,
        }

    summary = {
        "iac_scanner_version": initial_llm.get("iac_scanner_version"),
        "provider": initial_llm.get("provider"),
        "analysis_model": initial_llm.get("analysis_model"),
        "fix_model": initial_llm.get("fix_model"),
        "prompt_version": initial_llm.get("prompt_version"),
        "timings_seconds": timings,
        "llm": {
            "before_count": len(llm_before),
            "before_severities": _sev_counts(llm_before),
            "before_titles": [f.get("title") for f in llm_before],
            "after_count": len(llm_after),
            "after_severities": _sev_counts(llm_after),
            "after_titles": [f.get("title") for f in llm_after],
        },
        "checkov": {
            "before_failed_count": len(ckv_before),
            "before_passed_count": _checkov_passed_count(risky_ckv_raw),
            "after_failed_count": len(ckv_after),
            "after_passed_count": _checkov_passed_count(fixed_ckv_raw),
            "resolved_check_ids": resolved_ckv,
            "remaining_check_ids": remaining_ckv,
            "new_check_ids": new_ckv,
            "core_risks": core_status,
        },
    }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    lines = [
        "=== iac-scanner vs Checkov Comparison Summary ===",
        f"iac-scanner version : {summary['iac_scanner_version']}",
        f"Provider / model    : {summary['provider']} / {summary['analysis_model']}",
        f"Prompt version      : {summary['prompt_version']}",
        "",
        "--- Timings (seconds) ---",
        f"  LLM initial scan + fix : {timings.get('llm_initial_scan_and_fix_s')}s",
        f"  LLM re-scan (no-fix)   : {timings.get('llm_rescan_fixed_s')}s",
        f"  Checkov risky scan     : {timings.get('checkov_risky_s')}s",
        f"  Checkov fixed scan     : {timings.get('checkov_fixed_s')}s",
        "",
        "--- Finding Counts (Before -> After Fix) ---",
        f"  iac-scanner (LLM) : {len(llm_before)} -> {len(llm_after)}",
        f"  Checkov (rules)   : {len(ckv_before)} failed -> {len(ckv_after)} failed "
        f"(passed: {summary['checkov']['before_passed_count']} -> {summary['checkov']['after_passed_count']})",
        "",
        "--- LLM Findings (Before) ---",
    ]
    for f in llm_before:
        lines.append(f"  [{f.get('severity')}] {f.get('title')} ({f.get('location')})")
    lines.append("")
    lines.append("--- LLM Findings (After Fix) ---")
    if llm_after:
        for f in llm_after:
            lines.append(f"  [{f.get('severity')}] {f.get('title')} ({f.get('location')})")
    else:
        lines.append("  (none)")
    lines.append("")
    lines.append(f"--- Checkov Checks Resolved ({len(resolved_ckv)}) ---")
    lines.append("  " + (", ".join(resolved_ckv) if resolved_ckv else "(none)"))
    lines.append(f"--- Checkov Checks Remaining ({len(remaining_ckv)}) ---")
    lines.append("  " + (", ".join(remaining_ckv) if remaining_ckv else "(none)"))
    lines.append("")
    lines.append("--- Core 4 Intentional Risks (Verified by Checkov) ---")
    for name, st in core_status.items():
        status_str = "RESOLVED" if st["resolved"] else "STILL_OPEN"
        lines.append(
            f"  {name:18s}: {status_str} "
            f"(before={','.join(st['failed_before']) or 'none'}; "
            f"after={','.join(st['failed_after']) or 'none'})"
        )

    text = "\n".join(lines) + "\n"
    (out_dir / "summary.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
