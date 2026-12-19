#!/usr/bin/env python3
"""Independent deterministic ground-truth judge for Qwen4-35B-A3B Traffic Analyst.

Computes ground truth directly and independently from SQLite3 bgp_flows.db,
grades every factual field of the Qwen JSON output, verifies repeated live runs
(--runs N), and verifies corruption detection (--negative-test).
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from client.llm_client import assert_no_secrets_in_text, redact_secrets  # noqa: E402
from client.traffic_analyst import analyze_traffic  # noqa: E402

DEFAULT_DB_PATH = Path(
    os.environ.get("PMACCT_DB_PATH", str(PROJECT_ROOT / "data" / "bgp_flows.db"))
)
DEFAULT_ANALYSIS_PATH = PROJECT_ROOT / "data" / "latest_analysis.json"
DEFAULT_JUDGE_OUTPUT = PROJECT_ROOT / "data" / "latest_judge.json"
SHARE_TOLERANCE = 0.05


def _norm_attr(val: Any) -> str:
    if val is None:
        return ""
    return " ".join(str(val).strip().replace("_", " ").split())


def compute_independent_ground_truth(db_path: str | Path) -> dict[str, Any]:
    """Read SQLite3 bgp_flows.db independently and compute exact ground truth."""
    display_path = str(Path(db_path).expanduser().absolute())
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"SQLite DB not found: {display_path}")

    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        objs = {
            row[0]: row[1]
            for row in conn.execute(
                "SELECT name, type FROM sqlite_master "
                "WHERE type IN ('view', 'table') AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        source = None
        for name in ("v_bgp_flows", "acct_bgp", "acct_v9", "acct"):
            if name in objs:
                source = name
                break
        if source is None:
            if not objs:
                raise RuntimeError("SQLite database has no tables or views")
            source = sorted(objs.keys())[0]

        cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{source}")').fetchall()}
        if "net_dst" in cols:
            net_dst_sql = "COALESCE(net_dst, '')"
        elif "ip_dst" in cols and "mask_dst" in cols:
            net_dst_sql = (
                "CASE WHEN ip_dst IS NOT NULL AND ip_dst != '' "
                "THEN ip_dst || '/' || mask_dst ELSE '' END"
            )
        else:
            net_dst_sql = "COALESCE(ip_dst, '')"

        def c(name: str, default: str) -> str:
            return f"COALESCE({name}, {default})" if name in cols else default

        order_sql = (
            "ORDER BY stamp_inserted ASC, stamp_updated ASC"
            if ("stamp_inserted" in cols and "stamp_updated" in cols)
            else ("ORDER BY stamp_inserted ASC" if "stamp_inserted" in cols else "")
        )

        rows_raw = conn.execute(
            f"""
            SELECT
                {c('as_src', '0')} AS as_src,
                {c('as_dst', '0')} AS as_dst,
                {net_dst_sql} AS net_dst,
                {c('as_path', "''")} AS as_path,
                {c('comms', "''")} AS comms,
                {c('local_pref', '0')} AS local_pref,
                {c('packets', '0')} AS packets,
                {c('bytes', '0')} AS bytes,
                {c('stamp_inserted', "''")} AS stamp_inserted,
                {c('stamp_updated', "''")} AS stamp_updated
            FROM "{source}"
            {order_sql}
            """
        ).fetchall()
    finally:
        conn.close()

    rows: list[dict[str, Any]] = []
    for r in rows_raw:
        as_dst = int(r["as_dst"] or 0)
        net_dst = str(r["net_dst"] or "").strip()
        n_bytes = int(r["bytes"] or 0)
        n_packets = int(r["packets"] or 0)
        if as_dst <= 0 or not net_dst or net_dst in ("0.0.0.0/0", "0.0.0.0", "::/0", "::"):
            continue
        if n_bytes <= 0 or n_packets <= 0:
            continue
        rows.append(
            {
                "as_src": int(r["as_src"] or 0),
                "as_dst": as_dst,
                "net_dst": net_dst,
                "as_path": _norm_attr(r["as_path"]),
                "comms": _norm_attr(r["comms"]),
                "local_pref": int(r["local_pref"] or 0),
                "packets": n_packets,
                "bytes": n_bytes,
                "stamp_inserted": str(r["stamp_inserted"] or "").strip(),
                "stamp_updated": str(r["stamp_updated"] or "").strip(),
            }
        )

    ext_rows = [r for r in rows if r["as_path"]]
    active_rows = ext_rows if ext_rows else rows
    if not active_rows:
        raise RuntimeError(f"No valid BGP-enriched flow rows found in {path} ({source})")

    total_bytes = sum(r["bytes"] for r in active_rows)
    total_packets = sum(r["packets"] for r in active_rows)

    grouped: dict[tuple[int, str], dict[str, Any]] = {}
    state_timeline: dict[tuple[int, str], dict[tuple[str, int, str], dict[str, Any]]] = defaultdict(dict)

    for idx, r in enumerate(active_rows):
        k = (r["as_dst"], r["net_dst"])
        g = grouped.setdefault(
            k,
            {
                "as_dst": r["as_dst"],
                "net_dst": r["net_dst"],
                "as_paths": set(),
                "communities": set(),
                "local_prefs": set(),
                "total_bytes": 0,
                "total_packets": 0,
            },
        )
        g["total_bytes"] += r["bytes"]
        g["total_packets"] += r["packets"]
        if r["as_path"]:
            g["as_paths"].add(r["as_path"])
        if r["comms"]:
            g["communities"].add(r["comms"])
        g["local_prefs"].add(r["local_pref"])

        sk = (r["as_path"], r["local_pref"], r["comms"])
        ts = r["stamp_inserted"] or r["stamp_updated"] or f"row-{idx:06d}"
        ts_end = r["stamp_updated"] or r["stamp_inserted"] or ts
        st = state_timeline[k].get(sk)
        if st is None:
            state_timeline[k][sk] = {
                "as_path": r["as_path"],
                "local_pref": r["local_pref"],
                "comms": r["comms"],
                "first_seen": ts,
                "last_seen": ts_end,
                "first_idx": idx,
            }
        else:
            if ts < st["first_seen"]:
                st["first_seen"] = ts
            if ts_end > st["last_seen"]:
                st["last_seen"] = ts_end

    breakdown: list[dict[str, Any]] = []
    for g in grouped.values():
        share = round((g["total_bytes"] / total_bytes) * 100.0, 2) if total_bytes else 0.0
        breakdown.append(
            {
                "as_dst": g["as_dst"],
                "net_dst": g["net_dst"],
                "as_paths": sorted(g["as_paths"]),
                "communities": sorted(g["communities"]),
                "local_prefs": sorted(g["local_prefs"]),
                "total_bytes": g["total_bytes"],
                "total_packets": g["total_packets"],
                "byte_share_pct": share,
            }
        )
    breakdown.sort(key=lambda x: (-x["total_bytes"], x["as_dst"], x["net_dst"]))
    top = breakdown[0]

    shifts = []
    for (as_dst, net_dst), st_map in sorted(state_timeline.items()):
        if len(st_map) < 2:
            continue
        ordered = sorted(
            st_map.values(),
            key=lambda s: (s["first_seen"], s["first_idx"], s["last_seen"]),
        )
        shifts.append(
            {
                "affected_prefix": net_dst,
                "affected_as": as_dst,
                "before": {
                    "as_path": ordered[0]["as_path"],
                    "local_pref": ordered[0]["local_pref"],
                    "comms": ordered[0]["comms"],
                },
                "after": {
                    "as_path": ordered[-1]["as_path"],
                    "local_pref": ordered[-1]["local_pref"],
                    "comms": ordered[-1]["comms"],
                },
            }
        )

    if shifts:
        shift_gt = {
            "detected": True,
            "affected_prefix": shifts[0]["affected_prefix"],
            "affected_as": shifts[0]["affected_as"],
            "before": shifts[0]["before"],
            "after": shifts[0]["after"],
        }
    else:
        shift_gt = {
            "detected": False,
            "affected_prefix": None,
            "affected_as": None,
            "before": None,
            "after": None,
        }

    return {
        "db_path": display_path,
        "db_source": source,
        "total_rows": len(active_rows),
        "total_bytes": total_bytes,
        "total_packets": total_packets,
        "top_destination": {
            "as_dst": top["as_dst"],
            "net_dst": top["net_dst"],
            "bytes": top["total_bytes"],
            "packets": top["total_packets"],
            "byte_share_pct": top["byte_share_pct"],
        },
        "breakdown": breakdown,
        "bgp_policy_shift": shift_gt,
    }


def grade_analysis(
    analysis: dict[str, Any],
    ground_truth: dict[str, Any],
    *,
    llm_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically grade every factual field in Qwen's JSON analysis."""
    checks: list[dict[str, Any]] = []
    mismatches: list[str] = []

    def add_check(
        check_id: str,
        category: str,
        passed: bool,
        expected: Any,
        actual: Any,
        detail: str = "",
    ) -> None:
        checks.append(
            {
                "id": check_id,
                "category": category,
                "passed": bool(passed),
                "expected": expected,
                "actual": actual,
                "detail": detail or ("Exact match" if passed else f"Expected {expected!r}, got {actual!r}"),
            }
        )
        if not passed:
            mismatches.append(
                f"{check_id}: expected {expected!r}, got {actual!r}"
                + (f" ({detail})" if detail else "")
            )

    serialized = json.dumps(analysis)
    try:
        assert_no_secrets_in_text(serialized)
        add_check("security.no_secret_leak", "security", True, "no secrets", "no secrets", "Verified zero secret tokens")
    except Exception as exc:
        add_check("security.no_secret_leak", "security", False, "no secrets", "secret_detected", str(exc))

    if llm_meta is not None:
        add_check(
            "llm_meta.enable_thinking",
            "llm_runtime",
            llm_meta.get("enable_thinking") is False,
            False,
            llm_meta.get("enable_thinking"),
            "Thinking mode must be disabled",
        )
        add_check(
            "llm_meta.temperature",
            "llm_runtime",
            llm_meta.get("temperature") == 0.0,
            0.0,
            llm_meta.get("temperature"),
            "Temperature must be 0.0",
        )
        add_check(
            "llm_meta.response_format",
            "llm_runtime",
            llm_meta.get("response_format") == "json_object",
            "json_object",
            llm_meta.get("response_format"),
            "Strict JSON response_format required",
        )
        add_check(
            "llm_meta.reasoning_absent",
            "llm_runtime",
            llm_meta.get("reasoning_present") is False,
            False,
            llm_meta.get("reasoning_present"),
            "No thinking/reasoning tokens in response",
        )

    if not isinstance(analysis, dict):
        add_check("schema.root_object", "schema", False, "dict", type(analysis).__name__, "Analysis must be JSON object")
        return {
            "overall_pass": False,
            "passed_checks": sum(1 for c in checks if c["passed"]),
            "total_checks": len(checks),
            "mismatches": mismatches,
            "checks": checks,
        }

    # 1. Top Destination checks
    top_gt = ground_truth["top_destination"]
    top_act = analysis.get("top_destination") if isinstance(analysis.get("top_destination"), dict) else {}

    add_check("top_destination.as_dst", "top_destination", top_act.get("as_dst") == top_gt["as_dst"], top_gt["as_dst"], top_act.get("as_dst"))
    add_check("top_destination.net_dst", "top_destination", top_act.get("net_dst") == top_gt["net_dst"], top_gt["net_dst"], top_act.get("net_dst"))
    add_check("top_destination.bytes", "top_destination", top_act.get("bytes") == top_gt["bytes"], top_gt["bytes"], top_act.get("bytes"))
    add_check("top_destination.packets", "top_destination", top_act.get("packets") == top_gt["packets"], top_gt["packets"], top_act.get("packets"))

    act_share = top_act.get("byte_share_pct")
    share_ok = (
        isinstance(act_share, (int, float))
        and not isinstance(act_share, bool)
        and abs(float(act_share) - float(top_gt["byte_share_pct"])) <= SHARE_TOLERANCE
    )
    add_check(
        "top_destination.byte_share_pct",
        "top_destination",
        share_ok,
        top_gt["byte_share_pct"],
        act_share,
        f"Tolerance +/- {SHARE_TOLERANCE}%",
    )

    # 2. AS-Path & Community Breakdown checks
    gt_breakdown = ground_truth["breakdown"]
    act_breakdown_raw = analysis.get("as_path_and_community_breakdown")
    act_breakdown = act_breakdown_raw if isinstance(act_breakdown_raw, list) else []

    add_check(
        "breakdown.entry_count",
        "breakdown",
        len(act_breakdown) == len(gt_breakdown),
        len(gt_breakdown),
        len(act_breakdown),
        "Exact number of destination AS/prefix entries",
    )

    act_map: dict[tuple[Any, Any], dict[str, Any]] = {}
    for item in act_breakdown:
        if isinstance(item, dict):
            act_map[(item.get("as_dst"), item.get("net_dst"))] = item

    for gt_item in gt_breakdown:
        as_dst = gt_item["as_dst"]
        net_dst = gt_item["net_dst"]
        prefix_id = f"breakdown.AS{as_dst}_{net_dst}"
        act_item = act_map.get((as_dst, net_dst))

        add_check(
            f"{prefix_id}.present",
            "breakdown",
            act_item is not None,
            True,
            act_item is not None,
            f"Destination AS {as_dst} ({net_dst}) present",
        )
        if act_item is None:
            for field in ("total_bytes", "total_packets", "as_paths", "communities", "local_prefs"):
                add_check(f"{prefix_id}.{field}", "breakdown", False, gt_item[field], None, "Entry missing")
            continue

        add_check(f"{prefix_id}.total_bytes", "breakdown", act_item.get("total_bytes") == gt_item["total_bytes"], gt_item["total_bytes"], act_item.get("total_bytes"))
        add_check(f"{prefix_id}.total_packets", "breakdown", act_item.get("total_packets") == gt_item["total_packets"], gt_item["total_packets"], act_item.get("total_packets"))

        act_paths = sorted(_norm_attr(p) for p in act_item.get("as_paths", [])) if isinstance(act_item.get("as_paths"), list) else None
        add_check(f"{prefix_id}.as_paths", "breakdown", act_paths == gt_item["as_paths"], gt_item["as_paths"], act_paths)

        act_comms = sorted(_norm_attr(c) for c in act_item.get("communities", [])) if isinstance(act_item.get("communities"), list) else None
        add_check(f"{prefix_id}.communities", "breakdown", act_comms == gt_item["communities"], gt_item["communities"], act_comms)

        act_lps = (
            sorted(act_item.get("local_prefs", []))
            if isinstance(act_item.get("local_prefs"), list)
            and all(isinstance(x, int) and not isinstance(x, bool) for x in act_item.get("local_prefs", []))
            else None
        )
        add_check(f"{prefix_id}.local_prefs", "breakdown", act_lps == gt_item["local_prefs"], gt_item["local_prefs"], act_lps)

    # 3. BGP Policy Shift checks
    shift_gt = ground_truth["bgp_policy_shift"]
    shift_act = analysis.get("bgp_policy_shift") if isinstance(analysis.get("bgp_policy_shift"), dict) else {}

    add_check(
        "bgp_policy_shift.detected",
        "bgp_policy_shift",
        shift_act.get("detected") is shift_gt["detected"],
        shift_gt["detected"],
        shift_act.get("detected"),
    )

    if shift_gt["detected"]:
        add_check("bgp_policy_shift.affected_prefix", "bgp_policy_shift", shift_act.get("affected_prefix") == shift_gt["affected_prefix"], shift_gt["affected_prefix"], shift_act.get("affected_prefix"))
        add_check("bgp_policy_shift.affected_as", "bgp_policy_shift", shift_act.get("affected_as") == shift_gt["affected_as"], shift_gt["affected_as"], shift_act.get("affected_as"))

        for phase in ("before", "after"):
            p_gt = shift_gt[phase]
            p_act = shift_act.get(phase) if isinstance(shift_act.get(phase), dict) else {}
            act_ap = _norm_attr(p_act.get("as_path")) if isinstance(p_act.get("as_path"), str) else p_act.get("as_path")
            act_cm = _norm_attr(p_act.get("comms")) if isinstance(p_act.get("comms"), str) else p_act.get("comms")
            add_check(f"bgp_policy_shift.{phase}.as_path", "bgp_policy_shift", act_ap == p_gt["as_path"], p_gt["as_path"], act_ap)
            add_check(f"bgp_policy_shift.{phase}.local_pref", "bgp_policy_shift", p_act.get("local_pref") == p_gt["local_pref"], p_gt["local_pref"], p_act.get("local_pref"))
            add_check(f"bgp_policy_shift.{phase}.comms", "bgp_policy_shift", act_cm == p_gt["comms"], p_gt["comms"], act_cm)

        summary = shift_act.get("change_summary")
        summary_ok = (
            isinstance(summary, str)
            and len(summary.strip()) >= 20
            and shift_gt["affected_prefix"] in summary
            and str(shift_gt["affected_as"]) in summary
        )
        add_check(
            "bgp_policy_shift.change_summary",
            "bgp_policy_shift",
            summary_ok,
            f"non-empty summary citing {shift_gt['affected_prefix']} and AS {shift_gt['affected_as']}",
            (summary[:120] if isinstance(summary, str) else summary),
            "Grounded summary check",
        )

    # 4. Traffic Engineering Recommendation grounding checks
    te_act = (
        analysis.get("traffic_engineering_recommendation")
        if isinstance(analysis.get("traffic_engineering_recommendation"), dict)
        else {}
    )
    observed_pairs = {(b["as_dst"], b["net_dst"]) for b in gt_breakdown}
    te_pair = (te_act.get("target_as"), te_act.get("target_prefix"))
    add_check(
        "te_recommendation.target_grounded",
        "te_recommendation",
        te_pair in observed_pairs,
        sorted([f"AS{a}:{p}" for a, p in observed_pairs]),
        f"AS{te_pair[0]}:{te_pair[1]}",
        "target_as and target_prefix must match an observed BGP destination",
    )

    rec_action = te_act.get("recommended_action")
    rationale = te_act.get("rationale")
    add_check(
        "te_recommendation.recommended_action_nonempty",
        "te_recommendation",
        isinstance(rec_action, str) and len(rec_action.strip()) >= 20,
        "non-empty string (>=20 chars)",
        f"len={len(rec_action.strip())}" if isinstance(rec_action, str) else type(rec_action).__name__,
    )
    add_check(
        "te_recommendation.rationale_nonempty",
        "te_recommendation",
        isinstance(rationale, str) and len(rationale.strip()) >= 40,
        "non-empty string (>=40 chars)",
        f"len={len(rationale.strip())}" if isinstance(rationale, str) else type(rationale).__name__,
    )

    combined_te = f"{rec_action or ''} {rationale or ''}"
    cites_top = str(top_gt["as_dst"]) in combined_te and top_gt["net_dst"] in combined_te
    add_check(
        "te_recommendation.cites_top_destination",
        "te_recommendation",
        cites_top,
        f"mentions AS {top_gt['as_dst']} and {top_gt['net_dst']}",
        "cited" if cites_top else "missing top AS/prefix citation",
    )

    if shift_gt["detected"]:
        cites_shift = str(shift_gt["affected_as"]) in combined_te and shift_gt["affected_prefix"] in combined_te
        add_check(
            "te_recommendation.cites_policy_shift",
            "te_recommendation",
            cites_shift,
            f"mentions AS {shift_gt['affected_as']} and {shift_gt['affected_prefix']}",
            "cited" if cites_shift else "missing shifted AS/prefix citation",
        )

    passed_checks = sum(1 for c in checks if c["passed"])
    total_checks = len(checks)
    return {
        "overall_pass": (passed_checks == total_checks and len(mismatches) == 0),
        "passed_checks": passed_checks,
        "total_checks": total_checks,
        "mismatches": mismatches,
        "checks": checks,
    }


def run_negative_tests(valid_analysis: dict[str, Any], ground_truth: dict[str, Any]) -> dict[str, Any]:
    """Mutate factual fields in a valid analysis and assert the judge catches 100%."""
    def m_wrong_top_as(d: dict[str, Any]) -> None:
        d["top_destination"]["as_dst"] = int(d["top_destination"]["as_dst"]) + 997

    def m_altered_bytes(d: dict[str, Any]) -> None:
        d["top_destination"]["bytes"] = int(d["top_destination"]["bytes"]) + 123456
        if d.get("as_path_and_community_breakdown"):
            d["as_path_and_community_breakdown"][0]["total_bytes"] = (
                int(d["as_path_and_community_breakdown"][0]["total_bytes"]) + 123456
            )

    def m_wrong_post_shift_as_path(d: dict[str, Any]) -> None:
        if d.get("bgp_policy_shift", {}).get("detected"):
            d["bgp_policy_shift"]["after"]["as_path"] = "65003 65999"
        else:
            d["bgp_policy_shift"]["detected"] = True

    def m_wrong_community(d: dict[str, Any]) -> None:
        if d.get("bgp_policy_shift", {}).get("detected"):
            d["bgp_policy_shift"]["after"]["comms"] = "65003:999"
        if d.get("as_path_and_community_breakdown"):
            d["as_path_and_community_breakdown"][-1]["communities"] = ["65999:999"]

    def m_missing_policy_shift(d: dict[str, Any]) -> None:
        d["bgp_policy_shift"]["detected"] = not bool(ground_truth["bgp_policy_shift"]["detected"])

    def m_ungrounded_te(d: dict[str, Any]) -> None:
        d["traffic_engineering_recommendation"] = {
            "recommended_action": "Reroute AS 64999 prefix 192.0.2.0/24 immediately.",
            "target_prefix": "192.0.2.0/24",
            "target_as": 64999,
            "rationale": "",
        }

    mutations = [
        ("wrong_top_as", m_wrong_top_as),
        ("altered_bytes", m_altered_bytes),
        ("wrong_post_shift_as_path", m_wrong_post_shift_as_path),
        ("wrong_community", m_wrong_community),
        ("missing_policy_shift", m_missing_policy_shift),
        ("ungrounded_te_recommendation", m_ungrounded_te),
    ]

    cases: list[dict[str, Any]] = []
    for name, fn in mutations:
        corrupted = copy.deepcopy(valid_analysis)
        fn(corrupted)
        verdict = grade_analysis(corrupted, ground_truth)
        caught = (verdict["overall_pass"] is False) and (len(verdict["mismatches"]) > 0)
        cases.append(
            {
                "name": name,
                "caught": caught,
                "overall_pass": verdict["overall_pass"],
                "mismatch_count": len(verdict["mismatches"]),
                "mismatches": verdict["mismatches"][:5],
            }
        )

    cases_passed = sum(1 for c in cases if c["caught"])
    return {
        "executed": True,
        "all_caught": cases_passed == len(cases),
        "cases_passed": cases_passed,
        "cases_total": len(cases),
        "cases": cases,
    }


def run_judge_suite(
    db_path: str | Path = DEFAULT_DB_PATH,
    *,
    runs: int = 1,
    negative_test: bool = False,
    grade_only: bool = False,
    analysis_path: str | Path = DEFAULT_ANALYSIS_PATH,
    output_path: str | Path | None = DEFAULT_JUDGE_OUTPUT,
    timeout: int = 90,
) -> dict[str, Any]:
    db_display = str(Path(db_path).expanduser().absolute())
    db_file = Path(db_path).expanduser()
    ground_truth = compute_independent_ground_truth(db_file)

    run_results: list[dict[str, Any]] = []
    latest_verdict: dict[str, Any] | None = None
    latest_analysis_obj: dict[str, Any] | None = None

    if grade_only:
        a_path = Path(analysis_path).expanduser().resolve()
        if not a_path.is_file():
            raise FileNotFoundError(f"Saved analysis file not found: {a_path}")
        payload = json.loads(a_path.read_text(encoding="utf-8"))
        latest_analysis_obj = payload.get("analysis")
        llm_meta = payload.get("llm_meta")
        verdict = grade_analysis(latest_analysis_obj, ground_truth, llm_meta=llm_meta)
        latest_verdict = verdict
        run_results.append(
            {
                "run_index": 1,
                "overall_pass": verdict["overall_pass"],
                "passed_checks": verdict["passed_checks"],
                "total_checks": verdict["total_checks"],
                "mismatches": verdict["mismatches"],
                "latency_ms": (llm_meta or {}).get("latency_ms"),
                "model": (llm_meta or {}).get("model"),
                "enable_thinking": (llm_meta or {}).get("enable_thinking"),
            }
        )
        runs_requested = 1
    else:
        runs_requested = max(1, int(runs))
        for idx in range(1, runs_requested + 1):
            # Re-compute independent SQLite ground truth right alongside each live run
            # so any background pmacct flush between runs cannot cause stale-GT drift.
            ground_truth = compute_independent_ground_truth(db_file)
            live_payload = analyze_traffic(
                db_path=db_file,
                output_path=analysis_path,
                save_latest=True,
                timeout=timeout,
            )
            latest_analysis_obj = live_payload["analysis"]
            llm_meta = live_payload.get("llm_meta")
            verdict = grade_analysis(latest_analysis_obj, ground_truth, llm_meta=llm_meta)
            latest_verdict = verdict
            run_results.append(
                {
                    "run_index": idx,
                    "overall_pass": verdict["overall_pass"],
                    "passed_checks": verdict["passed_checks"],
                    "total_checks": verdict["total_checks"],
                    "mismatches": verdict["mismatches"],
                    "latency_ms": (llm_meta or {}).get("latency_ms"),
                    "model": (llm_meta or {}).get("model"),
                    "enable_thinking": (llm_meta or {}).get("enable_thinking"),
                }
            )

    runs_passed = sum(1 for r in run_results if r["overall_pass"])
    all_run_mismatches = [
        f"[run {r['run_index']}] {m}" for r in run_results for m in r["mismatches"]
    ]

    if negative_test:
        neg_result = run_negative_tests(latest_analysis_obj or {}, ground_truth)
    else:
        neg_result = {
            "executed": False,
            "all_caught": True,
            "cases_passed": 0,
            "cases_total": 0,
            "cases": [],
        }

    overall_pass = (
        runs_passed == runs_requested
        and len(all_run_mismatches) == 0
        and (neg_result["all_caught"] if negative_test else True)
    )

    scorecard = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "db_path": db_display,
        "db_source": ground_truth["db_source"],
        "overall_pass": overall_pass,
        "runs_requested": runs_requested,
        "runs_passed": runs_passed,
        "passed_checks": latest_verdict["passed_checks"] if latest_verdict else 0,
        "total_checks": latest_verdict["total_checks"] if latest_verdict else 0,
        "mismatches": all_run_mismatches,
        "checks": latest_verdict["checks"] if latest_verdict else [],
        "run_results": run_results,
        "negative_test": neg_result,
    }

    serialized = redact_secrets(json.dumps(scorecard, indent=2))
    assert_no_secrets_in_text(serialized)
    clean_scorecard = json.loads(serialized)

    if output_path is not None:
        out_file = Path(output_path).expanduser()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = out_file.with_suffix(".json.tmp")
        tmp_file.write_text(json.dumps(clean_scorecard, indent=2) + "\n", encoding="utf-8")
        tmp_file.replace(out_file)

    return clean_scorecard


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic SQLite ground-truth judge for Qwen4-35B-A3B Traffic Analyst"
    )
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="Path to SQLite3 bgp_flows.db")
    parser.add_argument("--runs", type=int, default=1, help="Number of live end-to-end LLM runs to verify")
    parser.add_argument(
        "--negative-test",
        action="store_true",
        help="Run mutation/corruption negative tests and assert judge catches 100%",
    )
    parser.add_argument(
        "--grade-only",
        action="store_true",
        help="Grade existing data/latest_analysis.json without invoking the LLM",
    )
    parser.add_argument("--analysis", default=str(DEFAULT_ANALYSIS_PATH), help="Path to latest_analysis.json")
    parser.add_argument("--output", default=str(DEFAULT_JUDGE_OUTPUT), help="Path to write latest_judge.json")
    parser.add_argument("--timeout", type=int, default=90, help="LLM timeout per run in seconds")
    args = parser.parse_args()

    try:
        scorecard = run_judge_suite(
            db_path=args.db,
            runs=args.runs,
            negative_test=args.negative_test,
            grade_only=args.grade_only,
            analysis_path=args.analysis,
            output_path=args.output,
            timeout=args.timeout,
        )
    except Exception as exc:
        print(f"ERROR: {redact_secrets(str(exc))}", file=sys.stderr)
        return 1

    print(json.dumps(scorecard, indent=2))
    return 0 if scorecard["overall_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

