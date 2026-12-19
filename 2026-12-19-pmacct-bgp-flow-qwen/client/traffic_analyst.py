#!/usr/bin/env python3
"""Live pmacct SQLite3 BGP+Flow Traffic Analyst powered by Local Qwen4-35B-A3B.

Reads enriched BGP+NetFlow rows from ~/pmacct-bgp-flow-qwen/data/bgp_flows.db,
builds deterministic SQLite evidence, queries Qwen4-35B-A3B in strict JSON mode
(temperature=0.0, enable_thinking=False), writes redacted JSON to
~/pmacct-bgp-flow-qwen/data/latest_analysis.json, and prints clean JSON to stdout.
"""

from __future__ import annotations

import argparse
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

from client.llm_client import (  # noqa: E402
    assert_no_secrets_in_text,
    chat_completion_json,
    redact_secrets,
)

DEFAULT_DB_PATH = Path(
    os.environ.get("PMACCT_DB_PATH", str(PROJECT_ROOT / "data" / "bgp_flows.db"))
)
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "data" / "latest_analysis.json"


def _normalize_as_path(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).strip()
    if not text:
        return ""
    text = text.replace("_", " ")
    return " ".join(text.split())


def _normalize_comms(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).strip()
    if not text:
        return ""
    text = text.replace("_", " ")
    return " ".join(text.split())


def _discover_source(conn: sqlite3.Connection) -> tuple[str, set[str]]:
    cur = conn.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('view', 'table') "
        "AND name NOT LIKE 'sqlite_%'"
    )
    objects = {row[0]: row[1] for row in cur.fetchall()}

    preferred = ["v_bgp_flows", "acct_bgp", "acct_v9", "acct"]
    chosen = None
    for candidate in preferred:
        if candidate in objects:
            chosen = candidate
            break
    if chosen is None:
        if not objects:
            raise RuntimeError("No tables or views found in SQLite database")
        chosen = sorted(objects.keys())[0]

    cols = {row[1] for row in conn.execute(f'PRAGMA table_info("{chosen}")').fetchall()}
    return chosen, cols


def load_bgp_flow_rows(db_path: str | Path) -> tuple[str, list[dict[str, Any]]]:
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")

    uri = f"file:{path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        source, cols = _discover_source(conn)

        if "net_dst" in cols:
            net_dst_expr = "COALESCE(net_dst, '')"
        elif "ip_dst" in cols and "mask_dst" in cols:
            net_dst_expr = (
                "CASE WHEN ip_dst IS NOT NULL AND ip_dst != '' "
                "THEN ip_dst || '/' || mask_dst ELSE '' END"
            )
        elif "ip_dst" in cols:
            net_dst_expr = "COALESCE(ip_dst, '')"
        else:
            raise RuntimeError(f"Table/view {source} has neither net_dst nor ip_dst column")

        if "net_src" in cols:
            net_src_expr = "COALESCE(net_src, '')"
        elif "ip_src" in cols and "mask_src" in cols:
            net_src_expr = (
                "CASE WHEN ip_src IS NOT NULL AND ip_src != '' "
                "THEN ip_src || '/' || mask_src ELSE '' END"
            )
        elif "ip_src" in cols:
            net_src_expr = "COALESCE(ip_src, '')"
        else:
            net_src_expr = "''"

        def col_or(name: str, default: str) -> str:
            return f"COALESCE({name}, {default})" if name in cols else default

        order_clause = (
            "ORDER BY stamp_inserted ASC, stamp_updated ASC"
            if ("stamp_inserted" in cols and "stamp_updated" in cols)
            else ("ORDER BY stamp_inserted ASC" if "stamp_inserted" in cols else "")
        )

        sql = f"""
            SELECT
                {col_or('as_src', '0')} AS as_src,
                {col_or('as_dst', '0')} AS as_dst,
                {net_src_expr} AS net_src,
                {net_dst_expr} AS net_dst,
                {col_or('as_path', "''")} AS as_path,
                {col_or('comms', "''")} AS comms,
                {col_or('local_pref', '0')} AS local_pref,
                {col_or('med', '0')} AS med,
                {col_or('peer_ip_src', "''")} AS peer_ip_src,
                {col_or('packets', '0')} AS packets,
                {col_or('bytes', '0')} AS bytes,
                {col_or('stamp_inserted', "''")} AS stamp_inserted,
                {col_or('stamp_updated', "''")} AS stamp_updated
            FROM "{source}"
            {order_clause}
        """
        raw_rows = [dict(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()

    cleaned: list[dict[str, Any]] = []
    for r in raw_rows:
        as_dst = int(r["as_dst"] or 0)
        net_dst = str(r["net_dst"] or "").strip()
        n_bytes = int(r["bytes"] or 0)
        n_packets = int(r["packets"] or 0)
        if as_dst <= 0 or not net_dst or net_dst in ("0.0.0.0/0", "0.0.0.0", "::/0", "::"):
            continue
        if n_bytes <= 0 or n_packets <= 0:
            continue
        cleaned.append(
            {
                "as_src": int(r["as_src"] or 0),
                "as_dst": as_dst,
                "net_src": str(r["net_src"] or "").strip(),
                "net_dst": net_dst,
                "as_path": _normalize_as_path(r["as_path"]),
                "comms": _normalize_comms(r["comms"]),
                "local_pref": int(r["local_pref"] or 0),
                "med": int(r["med"] or 0),
                "peer_ip_src": str(r["peer_ip_src"] or "").strip(),
                "packets": n_packets,
                "bytes": n_bytes,
                "stamp_inserted": str(r["stamp_inserted"] or "").strip(),
                "stamp_updated": str(r["stamp_updated"] or "").strip(),
            }
        )

    external_rows = [r for r in cleaned if r["as_path"]]
    return source, (external_rows if external_rows else cleaned)


def extract_deterministic_evidence(db_path: str | Path) -> dict[str, Any]:
    source, rows = load_bgp_flow_rows(db_path)
    if not rows:
        raise RuntimeError(f"No enriched BGP flow rows found in {db_path} ({source})")

    total_bytes = sum(r["bytes"] for r in rows)
    total_packets = sum(r["packets"] for r in rows)

    by_dest: dict[tuple[int, str], dict[str, Any]] = {}
    states_by_dest: dict[tuple[int, str], dict[tuple[str, int, str], dict[str, Any]]] = defaultdict(dict)

    for idx, r in enumerate(rows):
        key = (r["as_dst"], r["net_dst"])
        entry = by_dest.setdefault(
            key,
            {
                "as_dst": r["as_dst"],
                "net_dst": r["net_dst"],
                "as_paths": set(),
                "communities": set(),
                "local_prefs": set(),
                "total_bytes": 0,
                "total_packets": 0,
                "row_count": 0,
            },
        )
        entry["total_bytes"] += r["bytes"]
        entry["total_packets"] += r["packets"]
        entry["row_count"] += 1
        if r["as_path"]:
            entry["as_paths"].add(r["as_path"])
        if r["comms"]:
            entry["communities"].add(r["comms"])
        entry["local_prefs"].add(r["local_pref"])

        state_key = (r["as_path"], r["local_pref"], r["comms"])
        st = states_by_dest[key].get(state_key)
        ts = r["stamp_inserted"] or r["stamp_updated"] or f"row-{idx:06d}"
        ts_end = r["stamp_updated"] or r["stamp_inserted"] or ts
        if st is None:
            states_by_dest[key][state_key] = {
                "as_path": r["as_path"],
                "local_pref": r["local_pref"],
                "comms": r["comms"],
                "first_seen": ts,
                "last_seen": ts_end,
                "first_order": idx,
                "bytes": r["bytes"],
                "packets": r["packets"],
            }
        else:
            if ts < st["first_seen"]:
                st["first_seen"] = ts
            if ts_end > st["last_seen"]:
                st["last_seen"] = ts_end
            st["bytes"] += r["bytes"]
            st["packets"] += r["packets"]

    breakdown: list[dict[str, Any]] = []
    for entry in by_dest.values():
        share = round((entry["total_bytes"] / total_bytes) * 100.0, 2) if total_bytes else 0.0
        breakdown.append(
            {
                "as_dst": entry["as_dst"],
                "net_dst": entry["net_dst"],
                "as_paths": sorted(entry["as_paths"]),
                "communities": sorted(entry["communities"]),
                "local_prefs": sorted(entry["local_prefs"]),
                "total_bytes": entry["total_bytes"],
                "total_packets": entry["total_packets"],
                "byte_share_pct": share,
            }
        )

    breakdown.sort(key=lambda x: (-x["total_bytes"], x["as_dst"], x["net_dst"]))
    top = breakdown[0]
    top_destination = {
        "as_dst": top["as_dst"],
        "net_dst": top["net_dst"],
        "bytes": top["total_bytes"],
        "packets": top["total_packets"],
        "byte_share_pct": top["byte_share_pct"],
    }

    shifts: list[dict[str, Any]] = []
    for (as_dst, net_dst), st_map in sorted(states_by_dest.items()):
        if len(st_map) < 2:
            continue
        ordered = sorted(
            st_map.values(),
            key=lambda s: (s["first_seen"], s["first_order"], s["last_seen"]),
        )
        before_st = ordered[0]
        after_st = ordered[-1]
        shifts.append(
            {
                "affected_prefix": net_dst,
                "affected_as": as_dst,
                "before": {
                    "as_path": before_st["as_path"],
                    "local_pref": before_st["local_pref"],
                    "comms": before_st["comms"],
                    "first_seen": before_st["first_seen"],
                    "last_seen": before_st["last_seen"],
                    "bytes": before_st["bytes"],
                    "packets": before_st["packets"],
                },
                "after": {
                    "as_path": after_st["as_path"],
                    "local_pref": after_st["local_pref"],
                    "comms": after_st["comms"],
                    "first_seen": after_st["first_seen"],
                    "last_seen": after_st["last_seen"],
                    "bytes": after_st["bytes"],
                    "packets": after_st["packets"],
                },
                "distinct_state_count": len(ordered),
            }
        )

    if shifts:
        primary_shift = shifts[0]
        policy_shift = {
            "detected": True,
            "affected_prefix": primary_shift["affected_prefix"],
            "affected_as": primary_shift["affected_as"],
            "before": {
                "as_path": primary_shift["before"]["as_path"],
                "local_pref": primary_shift["before"]["local_pref"],
                "comms": primary_shift["before"]["comms"],
            },
            "after": {
                "as_path": primary_shift["after"]["as_path"],
                "local_pref": primary_shift["after"]["local_pref"],
                "comms": primary_shift["after"]["comms"],
            },
            "before_meta": primary_shift["before"],
            "after_meta": primary_shift["after"],
        }
    else:
        policy_shift = {
            "detected": False,
            "affected_prefix": None,
            "affected_as": None,
            "before": None,
            "after": None,
        }

    return {
        "db_source": source,
        "summary": {
            "total_rows": len(rows),
            "total_bytes": total_bytes,
            "total_packets": total_packets,
            "distinct_as_dst": sorted({r["as_dst"] for r in rows}),
            "distinct_net_dst": sorted({r["net_dst"] for r in rows}),
        },
        "top_destination": top_destination,
        "as_path_and_community_breakdown": [
            {
                "as_dst": b["as_dst"],
                "net_dst": b["net_dst"],
                "as_paths": b["as_paths"],
                "communities": b["communities"],
                "local_prefs": b["local_prefs"],
                "total_bytes": b["total_bytes"],
                "total_packets": b["total_packets"],
            }
            for b in breakdown
        ],
        "bgp_policy_shift": policy_shift,
    }


def _build_messages(evidence: dict[str, Any]) -> list[dict[str, str]]:
    system_prompt = (
        "You are a deterministic BGP and NetFlow Traffic Engineering Analyst. "
        "Return ONLY one compact valid JSON object matching the exact schema requested. "
        "STRICT FACTUALITY RULES:\n"
        "1. Copy EVERY integer, float, AS number, IP prefix, AS-path string, community string, "
        "and local_pref value VERBATIM from SQLITE_EVIDENCE. Never recalculate, round differently, "
        "omit, or invent any value.\n"
        "2. Keep as_paths, communities, and local_prefs sorted ascending, and keep "
        "as_path_and_community_breakdown ordered by total_bytes descending.\n"
        "3. REQUIRED FIELD: You MUST include bgp_policy_shift.change_summary as a non-empty 1-sentence string explicitly citing affected_prefix, "
        "affected_as, and the exact before->after as_path, local_pref, and comms.\n"
        "4. In traffic_engineering_recommendation:\n"
        "   - Set target_prefix and target_as to the top_destination prefix and AS.\n"
        "   - Keep recommended_action (1 sentence) and rationale (1-2 concise sentences) concrete "
        "and explicitly citing both the top destination AS/prefix/byte_share_pct AND the shifted "
        "AS/prefix and its before/after attributes."
    )

    schema_example = {
        "top_destination": {
            "as_dst": 0,
            "net_dst": "x.x.x.x/24",
            "bytes": 0,
            "packets": 0,
            "byte_share_pct": 0.0,
        },
        "as_path_and_community_breakdown": [
            {
                "as_dst": 0,
                "net_dst": "x.x.x.x/24",
                "as_paths": ["..."],
                "communities": ["..."],
                "local_prefs": [100],
                "total_bytes": 0,
                "total_packets": 0,
            }
        ],
        "bgp_policy_shift": {
            "detected": True,
            "affected_prefix": "x.x.x.x/24",
            "affected_as": 0,
            "before": {"as_path": "...", "local_pref": 100, "comms": "..."},
            "after": {"as_path": "...", "local_pref": 80, "comms": "..."},
            "change_summary": "...",
        },
        "traffic_engineering_recommendation": {
            "recommended_action": "...",
            "target_prefix": "x.x.x.x/24",
            "target_as": 0,
            "rationale": "...",
        },
    }

    prompt_evidence = {
        "summary": evidence["summary"],
        "top_destination": evidence["top_destination"],
        "as_path_and_community_breakdown": evidence["as_path_and_community_breakdown"],
        "bgp_policy_shift": {
            "detected": evidence["bgp_policy_shift"]["detected"],
            "affected_prefix": evidence["bgp_policy_shift"]["affected_prefix"],
            "affected_as": evidence["bgp_policy_shift"]["affected_as"],
            "before": evidence["bgp_policy_shift"]["before"],
            "after": evidence["bgp_policy_shift"]["after"],
        },
    }

    user_prompt = (
        "Answer the 4 operational traffic questions in compact strict JSON matching REQUIRED_SCHEMA "
        "using SQLITE_EVIDENCE verbatim.\n"
        f"REQUIRED_SCHEMA:\n{json.dumps(schema_example, separators=(',', ':'))}\n"
        f"SQLITE_EVIDENCE:\n{json.dumps(prompt_evidence, separators=(',', ':'))}"
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def analyze_traffic(
    db_path: str | Path = DEFAULT_DB_PATH,
    *,
    output_path: str | Path | None = DEFAULT_OUTPUT_PATH,
    save_latest: bool = True,
    timeout: int = 90,
) -> dict[str, Any]:
    display_db_path = str(Path(db_path).expanduser().absolute())
    evidence = extract_deterministic_evidence(db_path)
    messages = _build_messages(evidence)
    llm_resp = chat_completion_json(messages, max_tokens=1536, timeout=timeout)

    result = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "db_path": display_db_path,
        "db_source": evidence["db_source"],
        "llm_meta": llm_resp["meta"],
        "ground_truth_summary": evidence["summary"],
        "analysis": llm_resp["data"],
    }

    serialized = json.dumps(result, indent=2)
    serialized = redact_secrets(serialized)
    assert_no_secrets_in_text(serialized)
    clean_result = json.loads(serialized)

    if save_latest and output_path is not None:
        out_file = Path(output_path).expanduser()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = out_file.with_suffix(".json.tmp")
        tmp_file.write_text(json.dumps(clean_result, indent=2) + "\n", encoding="utf-8")
        tmp_file.replace(out_file)

    return clean_result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Query live pmacct SQLite3 DB and run Qwen4-35B-A3B traffic analysis"
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help="Path to pmacct SQLite3 database (default: ~/pmacct-bgp-flow-qwen/data/bgp_flows.db)",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PATH),
        help="Path to write latest_analysis.json",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not write latest_analysis.json",
    )
    parser.add_argument("--timeout", type=int, default=90, help="LLM request timeout in seconds")
    args = parser.parse_args()

    try:
        result = analyze_traffic(
            db_path=args.db,
            output_path=args.output,
            save_latest=not args.no_save,
            timeout=args.timeout,
        )
    except Exception as exc:
        print(f"ERROR: {redact_secrets(str(exc))}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

