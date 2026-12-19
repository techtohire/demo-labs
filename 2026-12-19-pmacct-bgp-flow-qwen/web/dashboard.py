#!/usr/bin/env python3
"""
Light-Theme Web Dashboard for pmacct BGP + Flow Enrichment & Qwen Traffic Analyst.

Serves a clean, executive-grade light-theme dashboard and JSON API on 127.0.0.1:8085
using Python 3.12 standard library only (no third-party dependencies).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


# Secret redaction patterns (defense in depth; this module NEVER reads .env)
_RE_URL = re.compile(r"https?://[^\s\"'<>)\]}]+", re.IGNORECASE)
_RE_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE)
_RE_SK_KEY = re.compile(r"\bsk-[A-Za-z0-9._-]{8,}\b")
_RE_ENV_SECRET = re.compile(
    r"\b(LLM_BASE_URL|LLM_API_KEY|OPENAI_API_KEY|API_KEY|AUTH_TOKEN|SECRET_KEY)\s*([=:])\s*[^\s,;\"']+",
    re.IGNORECASE,
)

ANALYST_LOCK = threading.Lock()
ANALYST_RUNNING = False


def redact_text(value: str) -> str:
    """Scrub URLs, API keys, and sensitive env assignments from any string."""
    if not isinstance(value, str) or not value:
        return value
    out = _RE_ENV_SECRET.sub(r"\1\2[REDACTED]", value)
    out = _RE_BEARER.sub(r"\1[REDACTED]", out)
    out = _RE_SK_KEY.sub("[REDACTED_KEY]", out)
    out = _RE_URL.sub("[REDACTED_URL]", out)
    return out


def redact_obj(obj: Any) -> Any:
    """Recursively redact sensitive patterns from JSON-serializable structures."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, list):
        return [redact_obj(item) for item in obj]
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            key_lower = str(k).lower()
            if any(
                tok in key_lower
                for tok in ("api_key", "base_url", "secret", "auth_token", "access_token", "refresh_token", "bearer_token", "password")
            ):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = redact_obj(v)
        return cleaned
    return obj


def _safe_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(val)
    except (ValueError, TypeError):
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return default


def _safe_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _normalize_cidr(net_val: Any, ip_val: Any, mask_val: Any) -> str:
    net_s = _safe_str(net_val)
    if net_s and "/" in net_s:
        return net_s
    base = net_s or _safe_str(ip_val)
    if not base:
        return ""
    mask_i = _safe_int(mask_val, -1)
    if mask_i >= 0:
        return f"{base}/{mask_i}"
    return base


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open SQLite in read-only mode so nfacctd writes are never blocked."""
    uri = f"file:{db_path.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    except sqlite3.OperationalError:
        conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


def _detect_source_relation(conn: sqlite3.Connection) -> tuple[str | None, list[str]]:
    """Detect preferred SQLite view/table containing pmacct BGP-enriched flows."""
    cur = conn.execute(
        "SELECT name, type FROM sqlite_master WHERE type IN ('view', 'table') AND name NOT LIKE 'sqlite_%'"
    )
    entries = [(row["name"], row["type"]) for row in cur.fetchall()]
    names = {name for name, _ in entries}

    preferred = ["v_bgp_flows", "acct_bgp", "acct_v9", "acct"]
    for candidate in preferred:
        if candidate in names:
            cols = [r["name"] for r in conn.execute(f'PRAGMA table_info("{candidate}")').fetchall()]
            if cols:
                return candidate, cols

    # Fallback: first view or table containing bytes and packets columns
    for name, _ in entries:
        cols = [r["name"] for r in conn.execute(f'PRAGMA table_info("{name}")').fetchall()]
        col_set = set(cols)
        if "bytes" in col_set and "packets" in col_set:
            return name, cols

    return None, []


def load_flow_rows(db_path: Path) -> tuple[str | None, list[dict[str, Any]], str | None]:
    """Read enriched flow rows from SQLite3 and normalize column names."""
    if not db_path.exists():
        return None, [], None
    conn = _connect_readonly(db_path)
    try:
        relation, cols = _detect_source_relation(conn)
        if not relation:
            return None, [], None
        col_set = set(cols)
        order_col = "stamp_inserted" if "stamp_inserted" in col_set else "bytes"
        cur = conn.execute(f'SELECT * FROM "{relation}" ORDER BY "{order_col}" DESC, bytes DESC')
        raw_rows = cur.fetchall()

        rows: list[dict[str, Any]] = []
        last_updated = ""
        for r in raw_rows:
            d = dict(r)
            net_src = _normalize_cidr(d.get("net_src"), d.get("ip_src"), d.get("mask_src"))
            net_dst = _normalize_cidr(d.get("net_dst"), d.get("ip_dst"), d.get("mask_dst"))
            stamp_inserted = _safe_str(d.get("stamp_inserted"))
            stamp_updated = _safe_str(d.get("stamp_updated")) or stamp_inserted
            if stamp_updated and stamp_updated > last_updated:
                last_updated = stamp_updated

            row = {
                "as_src": _safe_int(d.get("as_src")),
                "as_dst": _safe_int(d.get("as_dst")),
                "net_src": net_src,
                "net_dst": net_dst,
                "as_path": _safe_str(d.get("as_path")),
                "comms": _safe_str(d.get("comms")),
                "local_pref": _safe_int(d.get("local_pref")),
                "med": _safe_int(d.get("med")),
                "peer_ip_src": _safe_str(d.get("peer_ip_src") or d.get("peer_ip_dst")),
                "packets": _safe_int(d.get("packets")),
                "bytes": _safe_int(d.get("bytes")),
                "stamp_inserted": stamp_inserted,
                "stamp_updated": stamp_updated,
            }
            rows.append(row)

        return relation, rows, (last_updated or None)
    finally:
        conn.close()


def _select_external_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Focus traffic summaries on BGP-enriched external destination rows when present
    (as_dst > 0 and non-empty as_path or non-local AS), while keeping full raw rows
    available for inspection.
    """
    external = [
        r
        for r in rows
        if r["as_dst"] > 0
        and r["net_dst"] not in ("", "0.0.0.0/0")
        and (r["as_path"] != "" or r["comms"] != "" or r["as_dst"] != r["as_src"])
    ]
    if external:
        return external
    non_zero = [r for r in rows if r["as_dst"] > 0]
    return non_zero if non_zero else rows


def _compute_policy_shift(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Detect BGP policy shifts across time for destination prefixes.
    Prioritizes 203.0.113.0/24 if it shifted, otherwise any prefix with >=2 distinct
    (as_path, local_pref, comms) states over time.
    """
    by_prefix: dict[str, dict[tuple[str, int, str], dict[str, Any]]] = {}

    for r in rows:
        prefix = r["net_dst"]
        if not prefix or prefix == "0.0.0.0/0":
            continue
        state_key = (r["as_path"], r["local_pref"], r["comms"])
        bucket = by_prefix.setdefault(prefix, {})
        entry = bucket.get(state_key)
        ts_in = r["stamp_inserted"]
        ts_up = r["stamp_updated"] or ts_in
        if entry is None:
            bucket[state_key] = {
                "prefix": prefix,
                "as_dst": r["as_dst"],
                "as_path": r["as_path"],
                "local_pref": r["local_pref"],
                "comms": r["comms"],
                "med": r["med"],
                "peer_ip_src": r["peer_ip_src"],
                "first_seen": ts_in,
                "last_seen": ts_up,
                "bytes": r["bytes"],
                "packets": r["packets"],
                "row_count": 1,
            }
        else:
            entry["bytes"] += r["bytes"]
            entry["packets"] += r["packets"]
            entry["row_count"] += 1
            if ts_in and (not entry["first_seen"] or ts_in < entry["first_seen"]):
                entry["first_seen"] = ts_in
            if ts_up and (not entry["last_seen"] or ts_up > entry["last_seen"]):
                entry["last_seen"] = ts_up

    shifts: list[dict[str, Any]] = []
    for prefix, states_map in by_prefix.items():
        if len(states_map) < 2:
            continue
        ordered = sorted(
            states_map.values(),
            key=lambda s: (s["first_seen"] or "9999", len(s["as_path"].split()), -s["local_pref"]),
        )
        before = ordered[0]
        after = ordered[-1]
        changed: list[str] = []
        if before["as_path"] != after["as_path"]:
            changed.append("as_path")
        if before["local_pref"] != after["local_pref"]:
            changed.append("local_pref")
        if before["comms"] != after["comms"]:
            changed.append("comms")
        if before["med"] != after["med"]:
            changed.append("med")
        shifts.append(
            {
                "detected": True,
                "prefix": prefix,
                "as_dst": after["as_dst"] or before["as_dst"],
                "before": before,
                "after": after,
                "changed_fields": changed,
                "timeline": ordered,
            }
        )

    if shifts:
        # Prefer 203.0.113.0/24 as primary display if present
        shifts.sort(key=lambda s: (0 if s["prefix"] == "203.0.113.0/24" else 1, -len(s["changed_fields"]), s["prefix"]))
        primary = dict(shifts[0])
        primary["all_shifts"] = shifts
        return primary

    # No shift yet; if 203.0.113.0/24 exists in baseline, show its baseline state clearly
    baseline_only = None
    if "203.0.113.0/24" in by_prefix:
        baseline_only = list(by_prefix["203.0.113.0/24"].values())[0]
    return {
        "detected": False,
        "prefix": "203.0.113.0/24",
        "as_dst": baseline_only["as_dst"] if baseline_only else 65003,
        "before": baseline_only,
        "after": None,
        "changed_fields": [],
        "timeline": [baseline_only] if baseline_only else [],
        "all_shifts": [],
    }


def compute_metrics(db_path: Path) -> dict[str, Any]:
    """Compute live KPIs, per-AS, per-prefix, BGP table, and policy-shift comparison."""
    relation, all_rows, last_updated = load_flow_rows(db_path)
    scoped_rows = _select_external_rows(all_rows)

    total_bytes = sum(r["bytes"] for r in scoped_rows)
    total_packets = sum(r["packets"] for r in scoped_rows)

    # Per-AS breakdown
    as_map: dict[int, dict[str, Any]] = {}
    for r in scoped_rows:
        asn = r["as_dst"]
        entry = as_map.setdefault(
            asn,
            {
                "as_dst": asn,
                "bytes": 0,
                "packets": 0,
                "flow_rows": 0,
                "prefixes": set(),
                "as_paths": set(),
                "communities": set(),
                "local_prefs": set(),
            },
        )
        entry["bytes"] += r["bytes"]
        entry["packets"] += r["packets"]
        entry["flow_rows"] += 1
        if r["net_dst"]:
            entry["prefixes"].add(r["net_dst"])
        if r["as_path"]:
            entry["as_paths"].add(r["as_path"])
        if r["comms"]:
            entry["communities"].add(r["comms"])
        entry["local_prefs"].add(r["local_pref"])

    per_as: list[dict[str, Any]] = []
    for item in sorted(as_map.values(), key=lambda x: (-x["bytes"], x["as_dst"])):
        per_as.append(
            {
                "as_dst": item["as_dst"],
                "bytes": item["bytes"],
                "packets": item["packets"],
                "flow_rows": item["flow_rows"],
                "prefixes": sorted(item["prefixes"]),
                "as_paths": sorted(item["as_paths"]),
                "communities": sorted(item["communities"]),
                "local_prefs": sorted(item["local_prefs"]),
                "byte_share_pct": round((item["bytes"] / total_bytes * 100.0), 2) if total_bytes > 0 else 0.0,
                "packet_share_pct": round((item["packets"] / total_packets * 100.0), 2) if total_packets > 0 else 0.0,
            }
        )

    # Per-prefix breakdown
    prefix_map: dict[tuple[str, int], dict[str, Any]] = {}
    for r in scoped_rows:
        key = (r["net_dst"] or "unknown", r["as_dst"])
        entry = prefix_map.setdefault(
            key,
            {
                "net_dst": key[0],
                "as_dst": key[1],
                "bytes": 0,
                "packets": 0,
                "flow_rows": 0,
                "as_paths": set(),
                "communities": set(),
                "local_prefs": set(),
                "meds": set(),
            },
        )
        entry["bytes"] += r["bytes"]
        entry["packets"] += r["packets"]
        entry["flow_rows"] += 1
        if r["as_path"]:
            entry["as_paths"].add(r["as_path"])
        if r["comms"]:
            entry["communities"].add(r["comms"])
        entry["local_prefs"].add(r["local_pref"])
        entry["meds"].add(r["med"])

    per_prefix: list[dict[str, Any]] = []
    for item in sorted(prefix_map.values(), key=lambda x: (-x["bytes"], x["net_dst"])):
        per_prefix.append(
            {
                "net_dst": item["net_dst"],
                "as_dst": item["as_dst"],
                "bytes": item["bytes"],
                "packets": item["packets"],
                "flow_rows": item["flow_rows"],
                "as_paths": sorted(item["as_paths"]),
                "communities": sorted(item["communities"]),
                "local_prefs": sorted(item["local_prefs"]),
                "meds": sorted(item["meds"]),
                "byte_share_pct": round((item["bytes"] / total_bytes * 100.0), 2) if total_bytes > 0 else 0.0,
                "packet_share_pct": round((item["packets"] / total_packets * 100.0), 2) if total_packets > 0 else 0.0,
            }
        )

    policy_shift = _compute_policy_shift(scoped_rows)

    shift_summary = "Baseline BGP attributes active (no policy shift observed yet)"
    if policy_shift["detected"]:
        b = policy_shift["before"]
        a = policy_shift["after"]
        parts = []
        if b["as_path"] != a["as_path"]:
            parts.append(f"AS-path {b['as_path'] or 'none'} -> {a['as_path']}")
        if b["local_pref"] != a["local_pref"]:
            parts.append(f"LP {b['local_pref']} -> {a['local_pref']}")
        if b["comms"] != a["comms"]:
            parts.append(f"comm {b['comms'] or 'none'} -> {a['comms']}")
        shift_summary = f"{policy_shift['prefix']} (AS {policy_shift['as_dst']}): " + ", ".join(parts)

    top_as = per_as[0] if per_as else None
    top_prefix = per_prefix[0] if per_prefix else None

    return {
        "db_exists": db_path.exists(),
        "source_relation": relation,
        "last_updated": last_updated,
        "kpis": {
            "total_bytes": total_bytes,
            "total_packets": total_packets,
            "total_rows": len(scoped_rows),
            "all_db_rows": len(all_rows),
            "active_dest_ases": len(per_as),
            "active_prefixes": len(per_prefix),
            "top_as": {
                "as_dst": top_as["as_dst"],
                "bytes": top_as["bytes"],
                "packets": top_as["packets"],
                "byte_share_pct": top_as["byte_share_pct"],
            }
            if top_as
            else None,
            "top_prefix": {
                "net_dst": top_prefix["net_dst"],
                "as_dst": top_prefix["as_dst"],
                "bytes": top_prefix["bytes"],
                "packets": top_prefix["packets"],
                "byte_share_pct": top_prefix["byte_share_pct"],
            }
            if top_prefix
            else None,
            "policy_shift_detected": policy_shift["detected"],
            "policy_shift_summary": shift_summary,
        },
        "per_as": per_as,
        "per_prefix": per_prefix,
        "bgp_table": scoped_rows,
        "policy_shift": policy_shift,
    }


def _read_json_file(path: Path) -> tuple[bool, Any, str | None, str | None]:
    """Read a JSON file gracefully and apply defense-in-depth secret redaction."""
    if not path.exists():
        return False, None, None, None
    try:
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return True, redact_obj(data), mtime, None
    except Exception as exc:
        return False, None, None, redact_text(f"Failed to read {path.name}: {exc}")


def load_analyst_payload(data_dir: Path) -> dict[str, Any]:
    """Load latest_analysis.json and latest_judge.json with graceful empty states."""
    analysis_path = data_dir / "latest_analysis.json"
    judge_path = data_dir / "latest_judge.json"

    a_ok, a_data, a_time, a_err = _read_json_file(analysis_path)
    j_ok, j_data, j_time, j_err = _read_json_file(judge_path)

    return {
        "running": ANALYST_RUNNING,
        "analysis_available": a_ok,
        "analysis_updated_at": a_time,
        "analysis_error": a_err,
        "analysis": a_data,
        "judge_available": j_ok,
        "judge_updated_at": j_time,
        "judge_error": j_err,
        "judge": j_data,
    }


def run_analyst_and_judge(project_dir: Path, db_path: Path, data_dir: Path) -> tuple[int, dict[str, Any]]:
    """Invoke client/traffic_analyst.py and tests/judge.py live with timeout and redaction."""
    global ANALYST_RUNNING
    if not ANALYST_LOCK.acquire(blocking=False):
        return HTTPStatus.CONFLICT, {
            "ok": False,
            "error": "An analyst run is already in progress. Please wait a moment.",
        }

    ANALYST_RUNNING = True
    started = time.monotonic()
    try:
        analyst_script = project_dir / "client" / "traffic_analyst.py"
        judge_script = project_dir / "tests" / "judge.py"

        if not analyst_script.exists():
            return HTTPStatus.NOT_FOUND, {
                "ok": False,
                "error": "client/traffic_analyst.py is not available yet.",
            }

        # Run traffic analyst
        a_cmd = [sys.executable, str(analyst_script), "--db", str(db_path)]
        a_proc = subprocess.run(
            a_cmd,
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

        # Run judge deterministically against freshly saved latest_analysis.json & live DB
        j_exit = None
        j_err_msg = None
        if a_proc.returncode == 0 and judge_script.exists():
            j_cmd = [sys.executable, str(judge_script), "--db", str(db_path), "--grade-only"]
            j_proc = subprocess.run(
                j_cmd,
                cwd=str(project_dir),
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            j_exit = j_proc.returncode
            if j_proc.returncode != 0:
                j_err_msg = redact_text((j_proc.stderr or j_proc.stdout or "Judge returned non-zero").strip())[:400]

        payload = load_analyst_payload(data_dir)
        duration = round(time.monotonic() - started, 2)
        ok = a_proc.returncode == 0 and (j_exit is None or j_exit == 0)

        response: dict[str, Any] = {
            "ok": ok,
            "duration_sec": duration,
            "analyst_exit_code": a_proc.returncode,
            "judge_exit_code": j_exit,
            **payload,
        }
        if a_proc.returncode != 0:
            response["error"] = redact_text((a_proc.stderr or a_proc.stdout or "Analyst execution failed").strip())[:400]
        elif j_err_msg:
            response["warning"] = j_err_msg

        status = HTTPStatus.OK if ok else HTTPStatus.INTERNAL_SERVER_ERROR
        return status, response
    except subprocess.TimeoutExpired:
        return HTTPStatus.GATEWAY_TIMEOUT, {
            "ok": False,
            "error": "Traffic analyst execution timed out.",
        }
    except Exception as exc:
        return HTTPStatus.INTERNAL_SERVER_ERROR, {
            "ok": False,
            "error": redact_text(f"Execution error: {exc}"),
        }
    finally:
        ANALYST_RUNNING = False
        ANALYST_LOCK.release()


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>pmacct BGP + Flow Enrichment &amp; Qwen Traffic Analyst</title>
<style>
  :root {
    --bg-canvas: #f8fafc;
    --bg-surface: #ffffff;
    --bg-subtle: #f1f5f9;
    --border: #e2e8f0;
    --border-strong: #cbd5e1;
    --text-primary: #0f172a;
    --text-secondary: #334155;
    --text-muted: #475569;
    --blue: #2563eb;
    --blue-hover: #1d4ed8;
    --blue-soft: #eff6ff;
    --blue-border: #bfdbfe;
    --emerald: #059669;
    --emerald-soft: #ecfdf5;
    --emerald-border: #a7f3d0;
    --amber: #d97706;
    --amber-soft: #fffbeb;
    --amber-border: #fde68a;
    --red: #dc2626;
    --red-soft: #fef2f2;
    --red-border: #fecaca;
    --indigo: #4f46e5;
    --indigo-soft: #eef2ff;
    --indigo-border: #c7d2fe;
    --radius: 10px;
    --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04);
  }

  * {
    box-sizing: border-box;
  }

  html, body {
    margin: 0;
    padding: 0;
    background: var(--bg-canvas);
    color: var(--text-primary);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 14px;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }

  code, pre, .mono {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
  }

  /* Header Bar - Strictly Light Theme */
  .topbar {
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    box-shadow: var(--shadow-sm);
  }

  .topbar-inner {
    max-width: 1440px;
    margin: 0 auto;
    padding: 14px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }

  .brand {
    display: flex;
    align-items: center;
    gap: 12px;
  }

  .brand-icon {
    width: 38px;
    height: 38px;
    border-radius: 9px;
    background: var(--blue-soft);
    border: 1px solid var(--blue-border);
    color: var(--blue);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  .brand-title {
    margin: 0;
    font-size: 18px;
    font-weight: 700;
    color: var(--text-primary);
    letter-spacing: -0.015em;
  }

  .brand-subtitle {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: var(--text-muted);
  }

  .topbar-actions {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .status-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 600;
    background: var(--emerald-soft);
    color: var(--emerald);
    border: 1px solid var(--emerald-border);
  }

  .status-pill.warn {
    background: var(--amber-soft);
    color: var(--amber);
    border-color: var(--amber-border);
  }

  .status-pill.err {
    background: var(--red-soft);
    color: var(--red);
    border-color: var(--red-border);
  }

  .status-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: currentColor;
  }

  .btn {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 7px 14px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    border: 1px solid var(--border-strong);
    background: var(--bg-surface);
    color: var(--text-primary);
    transition: background 0.15s ease, border-color 0.15s ease;
  }

  .btn:hover:not(:disabled) {
    background: var(--bg-subtle);
    border-color: #94a3b8;
  }

  .btn:disabled {
    opacity: 0.6;
    cursor: not-allowed;
  }

  .btn-primary {
    background: var(--blue);
    border-color: var(--blue);
    color: #ffffff;
  }

  .btn-primary:hover:not(:disabled) {
    background: var(--blue-hover);
    border-color: var(--blue-hover);
  }

  .toggle-label {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12.5px;
    color: var(--text-secondary);
    padding: 6px 10px;
    background: var(--bg-subtle);
    border: 1px solid var(--border);
    border-radius: 8px;
    cursor: pointer;
    user-select: none;
  }

  .toggle-label input {
    accent-color: var(--blue);
    margin: 0;
  }

  /* Main Container */
  .container {
    max-width: 1440px;
    margin: 0 auto;
    padding: 20px 24px 40px;
    display: flex;
    flex-direction: column;
    gap: 20px;
  }

  .banner {
    padding: 10px 14px;
    border-radius: 8px;
    border: 1px solid var(--blue-border);
    background: var(--blue-soft);
    color: #1e40af;
    font-size: 13px;
    display: none;
    align-items: center;
    justify-content: space-between;
  }

  .banner.show {
    display: flex;
  }

  .banner.error {
    background: var(--red-soft);
    border-color: var(--red-border);
    color: var(--red);
  }

  .banner.success {
    background: var(--emerald-soft);
    border-color: var(--emerald-border);
    color: var(--emerald);
  }

  /* KPI Grid */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
  }

  @media (max-width: 1080px) {
    .kpi-grid {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }

  @media (max-width: 600px) {
    .kpi-grid {
      grid-template-columns: 1fr;
    }
  }

  .card {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    box-shadow: var(--shadow-sm);
  }

  .kpi-card {
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .kpi-label {
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--text-muted);
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  .kpi-value {
    font-size: 26px;
    font-weight: 700;
    color: var(--text-primary);
    letter-spacing: -0.02em;
    line-height: 1.2;
  }

  .kpi-sub {
    font-size: 12.5px;
    color: var(--text-muted);
  }

  /* Section Card Header */
  .section-header {
    padding: 14px 18px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    background: var(--bg-surface);
    border-top-left-radius: var(--radius);
    border-top-right-radius: var(--radius);
  }

  .section-title {
    margin: 0;
    font-size: 15px;
    font-weight: 700;
    color: var(--text-primary);
  }

  .section-sub {
    margin: 2px 0 0;
    font-size: 12.5px;
    color: var(--text-muted);
  }

  .section-body {
    padding: 16px 18px;
  }

  /* Two-Column Grid */
  .two-col {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }

  @media (max-width: 980px) {
    .two-col {
      grid-template-columns: 1fr;
    }
  }

  /* Proportional Horizontal Bars */
  .bar-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
    margin-bottom: 14px;
  }

  .bar-item {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }

  .bar-meta {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
    font-size: 13px;
  }

  .bar-name {
    font-weight: 600;
    color: var(--text-primary);
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }

  .bar-stats {
    color: var(--text-secondary);
    font-size: 12.5px;
    white-space: nowrap;
  }

  .bar-track {
    width: 100%;
    height: 10px;
    background: var(--bg-subtle);
    border: 1px solid var(--border);
    border-radius: 999px;
    overflow: hidden;
  }

  .bar-fill {
    height: 100%;
    border-radius: 999px;
    transition: width 0.3s ease;
  }

  /* Badges & Pills */
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11.5px;
    font-weight: 600;
    border: 1px solid var(--border);
    background: var(--bg-subtle);
    color: var(--text-secondary);
    white-space: nowrap;
  }

  .pill-blue {
    background: var(--blue-soft);
    border-color: var(--blue-border);
    color: var(--blue);
  }

  .pill-emerald {
    background: var(--emerald-soft);
    border-color: var(--emerald-border);
    color: var(--emerald);
  }

  .pill-amber {
    background: var(--amber-soft);
    border-color: var(--amber-border);
    color: var(--amber);
  }

  .pill-red {
    background: var(--red-soft);
    border-color: var(--red-border);
    color: var(--red);
  }

  .pill-indigo {
    background: var(--indigo-soft);
    border-color: var(--indigo-border);
    color: var(--indigo);
  }

  .code-chip {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 5px;
    background: var(--bg-subtle);
    border: 1px solid var(--border);
    color: var(--text-primary);
    font-size: 12px;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  }

  /* Policy Shift Before/After Panel */
  .shift-grid {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    gap: 16px;
    align-items: stretch;
  }

  @media (max-width: 860px) {
    .shift-grid {
      grid-template-columns: 1fr;
    }
    .shift-arrow {
      transform: rotate(90deg);
    }
  }

  .shift-box {
    border-radius: 9px;
    padding: 16px;
    border: 1px solid var(--border);
    background: var(--bg-canvas);
  }

  .shift-box.after {
    background: var(--blue-soft);
    border-color: var(--blue-border);
  }

  .shift-box-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 12px;
    padding-bottom: 8px;
    border-bottom: 1px solid var(--border);
  }

  .shift-box.after .shift-box-header {
    border-bottom-color: var(--blue-border);
  }

  .shift-box-title {
    font-weight: 700;
    font-size: 14px;
    color: var(--text-primary);
  }

  .shift-kv {
    display: grid;
    grid-template-columns: 120px 1fr;
    gap: 8px 10px;
    align-items: center;
    font-size: 13px;
  }

  .shift-k {
    color: var(--text-muted);
    font-weight: 600;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.03em;
  }

  .shift-v {
    color: var(--text-primary);
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }

  .shift-arrow {
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--blue);
    font-size: 22px;
    font-weight: 700;
  }

  /* Tables */
  .table-controls {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .search-input {
    padding: 6px 11px;
    border: 1px solid var(--border-strong);
    border-radius: 7px;
    background: var(--bg-surface);
    color: var(--text-primary);
    font-size: 13px;
    min-width: 240px;
  }

  .search-input:focus {
    outline: none;
    border-color: var(--blue);
    box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
  }

  .table-wrap {
    width: 100%;
    overflow-x: auto;
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }

  thead th {
    background: var(--bg-canvas);
    color: var(--text-muted);
    font-size: 11.5px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    text-align: left;
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
  }

  thead th.sortable {
    cursor: pointer;
    user-select: none;
  }

  thead th.sortable:hover {
    color: var(--text-primary);
    background: var(--bg-subtle);
  }

  tbody td {
    padding: 9px 12px;
    border-bottom: 1px solid var(--border);
    color: var(--text-secondary);
    vertical-align: middle;
  }

  .judge-table {
    table-layout: fixed;
    width: 100%;
  }

  .judge-table th:nth-child(1) { width: 22%; }
  .judge-table th:nth-child(2) { width: 12%; }
  .judge-table th:nth-child(3) { width: 20%; }
  .judge-table th:nth-child(4) { width: 20%; }
  .judge-table th:nth-child(5) { width: 19%; }
  .judge-table th:nth-child(6) { width: 7%; text-align: right; }

  .judge-table td {
    overflow-wrap: anywhere;
    word-break: break-word;
  }

  .judge-table td:last-child {
    text-align: right;
    white-space: nowrap;
  }

  tbody tr:last-child td {
    border-bottom: none;
  }

  tbody tr:hover {
    background: var(--bg-canvas);
  }

  .num {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }

  /* Analyst 4-Question Grid */
  .qa-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 16px;
  }

  @media (max-width: 980px) {
    .qa-grid {
      grid-template-columns: 1fr;
    }
  }

  .qa-card {
    background: var(--bg-canvas);
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .qa-q {
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--blue);
  }

  .qa-body {
    color: var(--text-primary);
    font-size: 13.5px;
  }

  .qa-kv {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 4px;
  }

  .judge-summary {
    padding: 12px 16px;
    border-radius: 9px;
    border: 1px solid var(--emerald-border);
    background: var(--emerald-soft);
    color: var(--emerald);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    margin-bottom: 14px;
    font-weight: 600;
  }

  .judge-summary.fail {
    background: var(--red-soft);
    border-color: var(--red-border);
    color: var(--red);
  }

  .judge-summary.empty {
    background: var(--bg-subtle);
    border-color: var(--border);
    color: var(--text-muted);
  }

  /* Collapsible Light-Theme JSON Viewer */
  details.raw-json {
    margin-top: 12px;
    border: 1px solid var(--border);
    border-radius: 8px;
    background: var(--bg-surface);
  }

  details.raw-json summary {
    padding: 9px 14px;
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-secondary);
    cursor: pointer;
    background: var(--bg-canvas);
    border-radius: 8px;
    user-select: none;
  }

  details.raw-json[open] summary {
    border-bottom: 1px solid var(--border);
    border-bottom-left-radius: 0;
    border-bottom-right-radius: 0;
  }

  details.raw-json pre {
    margin: 0;
    padding: 14px;
    background: var(--bg-canvas);
    color: var(--text-primary);
    font-size: 12px;
    line-height: 1.5;
    overflow-x: auto;
    max-height: 360px;
    border-bottom-left-radius: 8px;
    border-bottom-right-radius: 8px;
  }

  .empty-state {
    padding: 24px 16px;
    text-align: center;
    color: var(--text-muted);
    background: var(--bg-canvas);
    border: 1px dashed var(--border-strong);
    border-radius: 8px;
    font-size: 13.5px;
  }

  .footer {
    text-align: center;
    font-size: 12px;
    color: var(--text-muted);
    padding-top: 8px;
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <div class="brand-icon" aria-hidden="true">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="5" cy="12" r="2.5"></circle>
          <circle cx="19" cy="6" r="2.5"></circle>
          <circle cx="19" cy="18" r="2.5"></circle>
          <path d="M7.3 11l9.4-4"></path>
          <path d="M7.3 13l9.4 4"></path>
        </svg>
      </div>
      <div>
        <h1 class="brand-title">pmacct BGP + Flow Enrichment &amp; Qwen Traffic Analyst</h1>
        <p class="brand-subtitle">Live NetFlow v9 + BGP RIB attributes (SQLite3) with deterministic AI traffic analysis &amp; verification</p>
      </div>
    </div>

    <div class="topbar-actions">
      <span id="statusPill" class="status-pill warn">
        <span class="status-dot"></span>
        <span id="statusText">Connecting...</span>
      </span>
      <label class="toggle-label" title="Automatically poll /api/metrics and /api/analyst every 10 seconds">
        <input id="autoRefreshToggle" type="checkbox" checked />
        Auto-refresh (10s)
      </label>
      <button id="refreshBtn" class="btn" type="button">Refresh</button>
      <button id="runAnalystBtn" class="btn btn-primary" type="button">Run Qwen Analyst</button>
    </div>
  </div>
</header>

<main class="container">
  <div id="alertBanner" class="banner" role="status"></div>

  <!-- 1. KPI Summary Cards -->
  <section class="kpi-grid" aria-label="Key Performance Indicators">
    <div class="card kpi-card">
      <div class="kpi-label">
        <span>Total Enriched Bytes</span>
        <span class="pill pill-blue" id="kpiPrefixesPill">0 prefixes</span>
      </div>
      <div class="kpi-value" id="kpiTotalBytes">--</div>
      <div class="kpi-sub" id="kpiTotalBytesSub">Waiting for pmacct SQLite3 rows</div>
    </div>

    <div class="card kpi-card">
      <div class="kpi-label">
        <span>Total Enriched Packets</span>
        <span class="pill" id="kpiRowsPill">0 rows</span>
      </div>
      <div class="kpi-value" id="kpiTotalPackets">--</div>
      <div class="kpi-sub" id="kpiLastUpdated">Last flush: --</div>
    </div>

    <div class="card kpi-card">
      <div class="kpi-label">
        <span>Top Destination AS</span>
        <span class="pill pill-emerald" id="kpiTopShare">--%</span>
      </div>
      <div class="kpi-value" id="kpiTopAs">--</div>
      <div class="kpi-sub" id="kpiTopAsSub">No external AS traffic yet</div>
    </div>

    <div class="card kpi-card">
      <div class="kpi-label">
        <span>BGP Policy Shift Status</span>
        <span class="pill pill-amber" id="kpiShiftBadge">Checking</span>
      </div>
      <div class="kpi-value" id="kpiShiftValue" style="font-size: 20px;">--</div>
      <div class="kpi-sub" id="kpiShiftSub">Monitoring 203.0.113.0/24 attributes</div>
    </div>
  </section>

  <!-- 2. Per-AS and Per-Prefix Traffic Breakdown -->
  <section class="two-col" aria-label="Per-AS and Per-Prefix Traffic Breakdown">
    <div class="card">
      <div class="section-header">
        <div>
          <h2 class="section-title">Live Per-AS Traffic Breakdown</h2>
          <p class="section-sub">Destination AS byte and packet volume enriched via pmacct BGP daemon</p>
        </div>
        <span class="pill pill-blue" id="asCountBadge">0 ASes</span>
      </div>
      <div class="section-body">
        <div id="perAsBars" class="bar-list"></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Dest AS</th>
                <th>Prefixes</th>
                <th class="num">Bytes</th>
                <th class="num">Packets</th>
                <th class="num">Share</th>
              </tr>
            </thead>
            <tbody id="perAsTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="section-header">
        <div>
          <h2 class="section-title">Live Per-Prefix Traffic Breakdown</h2>
          <p class="section-sub">Destination CIDR prefixes matched against BGP RIB longest-prefix lookup</p>
        </div>
        <span class="pill pill-indigo" id="prefixCountBadge">0 prefixes</span>
      </div>
      <div class="section-body">
        <div id="perPrefixBars" class="bar-list"></div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Prefix</th>
                <th>Dest AS</th>
                <th class="num">Bytes</th>
                <th class="num">Packets</th>
                <th class="num">Share</th>
              </tr>
            </thead>
            <tbody id="perPrefixTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>
  </section>

  <!-- 3. Live BGP Policy Shift — Before vs After -->
  <section class="card" aria-label="Live BGP Policy Shift Comparison">
    <div class="section-header">
      <div>
        <h2 class="section-title">Live BGP Policy Shift &mdash; Before vs. After</h2>
        <p class="section-sub">Side-by-side BGP attribute comparison for <span class="mono">203.0.113.0/24</span> across pmacct SQLite3 history buckets</p>
      </div>
      <span id="shiftHeaderBadge" class="pill pill-amber">Baseline Only</span>
    </div>
    <div class="section-body" id="policyShiftContainer">
      <div class="empty-state">Waiting for BGP flow history in SQLite3...</div>
    </div>
  </section>

  <!-- 4. BGP AS-Path, Community & Attributes Table -->
  <section class="card" aria-label="BGP AS-Path, Community and Attributes Table">
    <div class="section-header">
      <div>
        <h2 class="section-title">BGP AS-Path, Community &amp; Attributes Table</h2>
        <p class="section-sub">Enriched NetFlow v9 + BGP RIB records from pmacct SQLite3 (click headers to sort)</p>
      </div>
      <div class="table-controls">
        <input id="bgpFilterInput" class="search-input" type="search" placeholder="Filter AS, prefix, path, community..." />
        <span class="pill" id="bgpRowCount">0 rows</span>
      </div>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th class="sortable" data-sort="stamp_inserted">Inserted</th>
            <th class="sortable" data-sort="as_src">AS Src</th>
            <th class="sortable" data-sort="as_dst">AS Dst</th>
            <th class="sortable" data-sort="net_dst">Prefix (Dst)</th>
            <th class="sortable" data-sort="as_path">AS Path</th>
            <th class="sortable" data-sort="comms">Communities</th>
            <th class="sortable num" data-sort="local_pref">Local Pref</th>
            <th class="sortable num" data-sort="med">MED</th>
            <th class="sortable" data-sort="peer_ip_src">Peer IP</th>
            <th class="sortable num" data-sort="packets">Packets</th>
            <th class="sortable num" data-sort="bytes">Bytes</th>
          </tr>
        </thead>
        <tbody id="bgpTableBody"></tbody>
      </table>
    </div>
  </section>

  <!-- 5. Qwen4-35B-A3B Traffic Analyst Output & Deterministic Judge Scorecard -->
  <section class="card" aria-label="Qwen Traffic Analyst Output and Deterministic Judge Scorecard">
    <div class="section-header">
      <div>
        <h2 class="section-title">Qwen4-35B-A3B Traffic Analyst &amp; Deterministic Judge Scorecard</h2>
        <p class="section-sub">Structured answers to the 4 operational traffic questions grounded in SQLite3 &amp; graded against deterministic ground truth</p>
      </div>
      <div class="table-controls">
        <span class="pill pill-blue" id="analystTimestamp">Not run yet</span>
        <span class="pill" id="judgeScoreBadge">No scorecard</span>
      </div>
    </div>
    <div class="section-body">
      <div id="analystCardsContainer">
        <div class="empty-state">No analyst output found yet. Run <span class="mono">client/traffic_analyst.py</span> or click <strong>Run Qwen Analyst</strong>.</div>
      </div>

      <details id="rawAnalysisDetails" class="raw-json">
        <summary>View Raw Qwen Analyst JSON (latest_analysis.json)</summary>
        <pre id="rawAnalysisPre">{}</pre>
      </details>

      <div style="margin-top: 20px;">
        <h3 style="margin: 0 0 10px; font-size: 14px; font-weight: 700; color: var(--text-primary);">Deterministic Ground-Truth Judge Scorecard</h3>
        <div id="judgeSummaryBox" class="judge-summary empty">Waiting for latest_judge.json...</div>
        <div class="table-wrap" id="judgeTableWrap" style="display: none;">
          <table class="judge-table">
            <thead>
              <tr>
                <th>Check ID</th>
                <th>Category</th>
                <th>Expected (SQLite3 Ground Truth)</th>
                <th>Actual (Qwen JSON)</th>
                <th>Detail</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody id="judgeTableBody"></tbody>
          </table>
        </div>
        <details id="rawJudgeDetails" class="raw-json">
          <summary>View Raw Judge Scorecard JSON (latest_judge.json)</summary>
          <pre id="rawJudgePre">{}</pre>
        </details>
      </div>
    </div>
  </section>

  <footer class="footer">
    pmacct NetFlow v9 + BGP RIB SQLite3 Enrichment &middot; Local Qwen4-35B-A3B Traffic Analyst &middot; Serving on 127.0.0.1:8085
  </footer>
</main>

<script id="initialState" type="application/json">__INITIAL_STATE_JSON__</script>
<script>
(() => {
  const BAR_COLORS = ["#2563eb", "#059669", "#d97706", "#4f46e5", "#0891b2", "#dc2626"];
  let latestMetrics = null;
  let sortCol = "stamp_inserted";
  let sortDir = "desc";
  let refreshTimer = null;

  function esc(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtBytes(n) {
    const num = Number(n) || 0;
    if (num >= 1e9) return (num / 1e9).toFixed(2) + " GB";
    if (num >= 1e6) return (num / 1e6).toFixed(2) + " MB";
    if (num >= 1e3) return (num / 1e3).toFixed(1) + " KB";
    return num.toLocaleString() + " B";
  }

  function fmtNum(n) {
    return (Number(n) || 0).toLocaleString();
  }

  function showBanner(msg, type = "info") {
    const el = document.getElementById("alertBanner");
    el.className = "banner show" + (type === "error" ? " error" : type === "success" ? " success" : "");
    el.innerHTML = `<span>${esc(msg)}</span><button class="btn" style="padding:3px 9px;font-size:12px;" onclick="this.parentElement.classList.remove('show')">Dismiss</button>`;
  }

  function renderMetrics(m) {
    latestMetrics = m;
    const k = m.kpis || {};
    const pill = document.getElementById("statusPill");
    const statusText = document.getElementById("statusText");

    if (!m.db_exists) {
      pill.className = "status-pill warn";
      statusText.textContent = "Waiting for SQLite DB";
    } else if ((k.total_rows || 0) === 0) {
      pill.className = "status-pill warn";
      statusText.textContent = "DB ready · 0 rows";
    } else {
      pill.className = "status-pill";
      statusText.textContent = `Live · ${fmtNum(k.total_rows)} enriched rows`;
    }

    // KPI Cards
    document.getElementById("kpiTotalBytes").textContent = fmtBytes(k.total_bytes || 0);
    document.getElementById("kpiTotalBytesSub").textContent = `${fmtNum(k.total_bytes || 0)} bytes across ${k.active_dest_ases || 0} destination AS(es)`;
    document.getElementById("kpiPrefixesPill").textContent = `${k.active_prefixes || 0} prefix${(k.active_prefixes || 0) === 1 ? "" : "es"}`;

    document.getElementById("kpiTotalPackets").textContent = fmtNum(k.total_packets || 0);
    document.getElementById("kpiRowsPill").textContent = `${fmtNum(k.total_rows || 0)} rows`;
    document.getElementById("kpiLastUpdated").textContent = `Last flush: ${m.last_updated || "--"}`;

    if (k.top_as) {
      document.getElementById("kpiTopAs").textContent = `AS ${k.top_as.as_dst}`;
      document.getElementById("kpiTopShare").textContent = `${k.top_as.byte_share_pct}% bytes`;
      const topPfx = k.top_prefix ? `${k.top_prefix.net_dst} · ` : "";
      document.getElementById("kpiTopAsSub").textContent = `${topPfx}${fmtBytes(k.top_as.bytes)} (${fmtNum(k.top_as.packets)} pkts)`;
    } else {
      document.getElementById("kpiTopAs").textContent = "--";
      document.getElementById("kpiTopShare").textContent = "--%";
      document.getElementById("kpiTopAsSub").textContent = "No destination AS rows yet";
    }

    const shiftBadge = document.getElementById("kpiShiftBadge");
    if (k.policy_shift_detected) {
      shiftBadge.className = "pill pill-emerald";
      shiftBadge.textContent = "Detected";
      document.getElementById("kpiShiftValue").textContent = m.policy_shift?.prefix || "Shift Active";
      document.getElementById("kpiShiftSub").textContent = k.policy_shift_summary || "";
    } else {
      shiftBadge.className = "pill pill-amber";
      shiftBadge.textContent = "Baseline";
      document.getElementById("kpiShiftValue").textContent = "No Shift Yet";
      document.getElementById("kpiShiftSub").textContent = k.policy_shift_summary || "";
    }

    // Per-AS Bars + Table
    const perAs = m.per_as || [];
    document.getElementById("asCountBadge").textContent = `${perAs.length} AS${perAs.length === 1 ? "" : "es"}`;
    const asBarsEl = document.getElementById("perAsBars");
    const asBodyEl = document.getElementById("perAsTableBody");
    if (!perAs.length) {
      asBarsEl.innerHTML = `<div class="empty-state">No per-AS flow records yet.</div>`;
      asBodyEl.innerHTML = "";
    } else {
      asBarsEl.innerHTML = perAs.map((row, idx) => {
        const color = BAR_COLORS[idx % BAR_COLORS.length];
        const width = Math.max(2, Math.min(100, row.byte_share_pct || 0));
        return `
          <div class="bar-item">
            <div class="bar-meta">
              <span class="bar-name">
                <span class="pill pill-blue">AS ${esc(row.as_dst)}</span>
                <span class="mono" style="font-size:12px;color:var(--text-muted);">${esc((row.prefixes || []).join(", "))}</span>
              </span>
              <span class="bar-stats"><strong>${fmtBytes(row.bytes)}</strong> &middot; ${row.byte_share_pct}%</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill" style="width:${width}%;background:${color};"></div>
            </div>
          </div>`;
      }).join("");

      asBodyEl.innerHTML = perAs.map(row => `
        <tr>
          <td><strong>AS ${esc(row.as_dst)}</strong></td>
          <td class="mono">${esc((row.prefixes || []).join(", ") || "--")}</td>
          <td class="num" title="${fmtNum(row.bytes)} bytes">${fmtBytes(row.bytes)}</td>
          <td class="num">${fmtNum(row.packets)}</td>
          <td class="num"><span class="pill pill-blue">${row.byte_share_pct}%</span></td>
        </tr>`).join("");
    }

    // Per-Prefix Bars + Table
    const perPfx = m.per_prefix || [];
    document.getElementById("prefixCountBadge").textContent = `${perPfx.length} prefix${perPfx.length === 1 ? "" : "es"}`;
    const pfxBarsEl = document.getElementById("perPrefixBars");
    const pfxBodyEl = document.getElementById("perPrefixTableBody");
    if (!perPfx.length) {
      pfxBarsEl.innerHTML = `<div class="empty-state">No per-prefix flow records yet.</div>`;
      pfxBodyEl.innerHTML = "";
    } else {
      pfxBarsEl.innerHTML = perPfx.map((row, idx) => {
        const color = BAR_COLORS[idx % BAR_COLORS.length];
        const width = Math.max(2, Math.min(100, row.byte_share_pct || 0));
        return `
          <div class="bar-item">
            <div class="bar-meta">
              <span class="bar-name">
                <span class="code-chip">${esc(row.net_dst)}</span>
                <span class="pill">AS ${esc(row.as_dst)}</span>
              </span>
              <span class="bar-stats"><strong>${fmtBytes(row.bytes)}</strong> &middot; ${row.byte_share_pct}%</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill" style="width:${width}%;background:${color};"></div>
            </div>
          </div>`;
      }).join("");

      pfxBodyEl.innerHTML = perPfx.map(row => `
        <tr>
          <td><span class="code-chip">${esc(row.net_dst)}</span></td>
          <td>AS ${esc(row.as_dst)}</td>
          <td class="num" title="${fmtNum(row.bytes)} bytes">${fmtBytes(row.bytes)}</td>
          <td class="num">${fmtNum(row.packets)}</td>
          <td class="num"><span class="pill pill-indigo">${row.byte_share_pct}%</span></td>
        </tr>`).join("");
    }

    // Policy Shift Panel
    renderPolicyShift(m.policy_shift);

    // BGP Attributes Table
    renderBgpTable();
  }

  function renderPolicyShift(ps) {
    const container = document.getElementById("policyShiftContainer");
    const badge = document.getElementById("shiftHeaderBadge");

    if (!ps || (!ps.before && !ps.after)) {
      badge.className = "pill pill-amber";
      badge.textContent = "Waiting for Data";
      container.innerHTML = `<div class="empty-state">No BGP history rows observed for <span class="mono">203.0.113.0/24</span> yet.</div>`;
      return;
    }

    if (!ps.detected) {
      badge.className = "pill pill-amber";
      badge.textContent = "Baseline Only";
      const b = ps.before;
      container.innerHTML = `
        <div class="shift-grid">
          <div class="shift-box">
            <div class="shift-box-header">
              <span class="shift-box-title">Baseline Policy &mdash; <span class="mono">${esc(ps.prefix)}</span> (AS ${esc(ps.as_dst)})</span>
              <span class="pill">Active</span>
            </div>
            <div class="shift-kv">
              <span class="shift-k">AS Path</span><span class="shift-v"><span class="code-chip">${esc(b.as_path || "--")}</span></span>
              <span class="shift-k">Local Pref</span><span class="shift-v"><span class="code-chip">${esc(b.local_pref)}</span></span>
              <span class="shift-k">Communities</span><span class="shift-v"><span class="code-chip">${esc(b.comms || "--")}</span></span>
              <span class="shift-k">MED</span><span class="shift-v">${esc(b.med)}</span>
              <span class="shift-k">First / Last</span><span class="shift-v mono" style="font-size:12px;">${esc(b.first_seen)} &rarr; ${esc(b.last_seen)}</span>
              <span class="shift-k">Volume</span><span class="shift-v">${fmtBytes(b.bytes)} (${fmtNum(b.packets)} pkts)</span>
            </div>
          </div>
          <div class="shift-arrow" aria-hidden="true">&rarr;</div>
          <div class="shift-box" style="display:flex;align-items:center;justify-content:center;">
            <div class="empty-state" style="width:100%;border:none;background:transparent;">
              Policy shift not yet applied. Run <span class="mono">demo/04_bgp_policy_shift.sh</span> to observe live AS-path prepending, community update, and local_pref change.
            </div>
          </div>
        </div>`;
      return;
    }

    const b = ps.before;
    const a = ps.after;
    const changed = new Set(ps.changed_fields || []);
    badge.className = "pill pill-emerald";
    badge.textContent = `Shift Confirmed · ${ps.changed_fields.length} attributes changed`;

    const diffPill = (field) => changed.has(field) ? `<span class="pill pill-amber">CHANGED</span>` : "";

    container.innerHTML = `
      <div class="shift-grid">
        <div class="shift-box">
          <div class="shift-box-header">
            <span class="shift-box-title">Before (Baseline) &mdash; <span class="mono">${esc(ps.prefix)}</span></span>
            <span class="pill">AS ${esc(ps.as_dst)}</span>
          </div>
          <div class="shift-kv">
            <span class="shift-k">AS Path</span><span class="shift-v"><span class="code-chip">${esc(b.as_path || "--")}</span></span>
            <span class="shift-k">Local Pref</span><span class="shift-v"><span class="code-chip">${esc(b.local_pref)}</span></span>
            <span class="shift-k">Communities</span><span class="shift-v"><span class="code-chip">${esc(b.comms || "--")}</span></span>
            <span class="shift-k">MED</span><span class="shift-v">${esc(b.med)}</span>
            <span class="shift-k">First / Last</span><span class="shift-v mono" style="font-size:12px;">${esc(b.first_seen)} &rarr; ${esc(b.last_seen)}</span>
            <span class="shift-k">Traffic</span><span class="shift-v">${fmtBytes(b.bytes)} (${fmtNum(b.packets)} pkts)</span>
          </div>
        </div>

        <div class="shift-arrow" aria-hidden="true">&rarr;</div>

        <div class="shift-box after">
          <div class="shift-box-header">
            <span class="shift-box-title">After (Policy Shift) &mdash; <span class="mono">${esc(ps.prefix)}</span></span>
            <span class="pill pill-emerald">Live Shifted</span>
          </div>
          <div class="shift-kv">
            <span class="shift-k">AS Path</span><span class="shift-v"><span class="code-chip">${esc(a.as_path || "--")}</span>${diffPill("as_path")}</span>
            <span class="shift-k">Local Pref</span><span class="shift-v"><span class="code-chip">${esc(a.local_pref)}</span>${diffPill("local_pref")}</span>
            <span class="shift-k">Communities</span><span class="shift-v"><span class="code-chip">${esc(a.comms || "--")}</span>${diffPill("comms")}</span>
            <span class="shift-k">MED</span><span class="shift-v">${esc(a.med)}${diffPill("med")}</span>
            <span class="shift-k">First / Last</span><span class="shift-v mono" style="font-size:12px;">${esc(a.first_seen)} &rarr; ${esc(a.last_seen)}</span>
            <span class="shift-k">Traffic</span><span class="shift-v">${fmtBytes(a.bytes)} (${fmtNum(a.packets)} pkts)</span>
          </div>
        </div>
      </div>`;
  }

  function renderBgpTable() {
    const tbody = document.getElementById("bgpTableBody");
    const countEl = document.getElementById("bgpRowCount");
    const query = (document.getElementById("bgpFilterInput").value || "").trim().toLowerCase();
    const rows = (latestMetrics && latestMetrics.bgp_table) ? [...latestMetrics.bgp_table] : [];

    const filtered = query
      ? rows.filter(r =>
          [r.as_src, r.as_dst, r.net_dst, r.as_path, r.comms, r.local_pref, r.med, r.peer_ip_src, r.stamp_inserted]
            .join(" ")
            .toLowerCase()
            .includes(query)
        )
      : rows;

    const numCols = new Set(["as_src", "as_dst", "local_pref", "med", "packets", "bytes"]);
    filtered.sort((a, b) => {
      const av = a[sortCol];
      const bv = b[sortCol];
      let cmp = 0;
      if (numCols.has(sortCol)) {
        cmp = (Number(av) || 0) - (Number(bv) || 0);
      } else {
        cmp = String(av || "").localeCompare(String(bv || ""));
      }
      return sortDir === "asc" ? cmp : -cmp;
    });

    countEl.textContent = `${filtered.length} row${filtered.length === 1 ? "" : "s"}`;

    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="11" style="text-align:center;color:var(--text-muted);padding:20px;">No matching enriched BGP flow records.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map(r => `
      <tr>
        <td class="mono" style="font-size:12px;white-space:nowrap;">${esc(r.stamp_inserted || "--")}</td>
        <td>AS ${esc(r.as_src)}</td>
        <td><strong>AS ${esc(r.as_dst)}</strong></td>
        <td><span class="code-chip">${esc(r.net_dst || "--")}</span></td>
        <td><span class="code-chip">${esc(r.as_path || "--")}</span></td>
        <td><span class="code-chip">${esc(r.comms || "--")}</span></td>
        <td class="num">${esc(r.local_pref)}</td>
        <td class="num">${esc(r.med)}</td>
        <td class="mono" style="font-size:12px;">${esc(r.peer_ip_src || "--")}</td>
        <td class="num">${fmtNum(r.packets)}</td>
        <td class="num" title="${fmtNum(r.bytes)} bytes"><strong>${fmtBytes(r.bytes)}</strong></td>
      </tr>`).join("");
  }

  function renderAnalyst(data) {
    const tsEl = document.getElementById("analystTimestamp");
    const cardsEl = document.getElementById("analystCardsContainer");
    const rawAnalysisPre = document.getElementById("rawAnalysisPre");
    const judgeBadge = document.getElementById("judgeScoreBadge");
    const judgeSummaryBox = document.getElementById("judgeSummaryBox");
    const judgeTableWrap = document.getElementById("judgeTableWrap");
    const judgeTableBody = document.getElementById("judgeTableBody");
    const rawJudgePre = document.getElementById("rawJudgePre");

    if (!data || !data.analysis_available || !data.analysis) {
      tsEl.textContent = "Not run yet";
      cardsEl.innerHTML = `<div class="empty-state">No analyst output found yet (<span class="mono">data/latest_analysis.json</span>). Click <strong>Run Qwen Analyst</strong> once live flows are collected.</div>`;
      rawAnalysisPre.textContent = "{}";
    } else {
      const root = data.analysis;
      const meta = root.llm_meta || {};
      tsEl.textContent = `Updated: ${root.generated_at || data.analysis_updated_at || "recent"}`;
      // Support either nested { analysis: {...} } or flat schema
      const a = (root.analysis || root.result || root);
      rawAnalysisPre.textContent = JSON.stringify(root, null, 2);

      const td = a.top_destination || {};
      const breakdown = Array.isArray(a.as_path_and_community_breakdown) ? a.as_path_and_community_breakdown : [];
      const ps = a.bgp_policy_shift || {};
      const te = a.traffic_engineering_recommendation || {};

      const metaBarHtml = meta.model
        ? `<div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;padding:10px 12px;background:var(--bg-canvas);border:1px solid var(--border);border-radius:8px;align-items:center;">
            <span class="pill pill-blue">Model: ${esc(meta.model)}</span>
            <span class="pill">temp=${esc(meta.temperature ?? 0.0)}</span>
            <span class="pill">thinking=${esc(meta.enable_thinking ?? false)}</span>
            <span class="pill">format=${esc(meta.response_format || "json_object")}</span>
            ${meta.latency_ms !== undefined ? `<span class="pill pill-emerald">latency=${fmtNum(meta.latency_ms)} ms</span>` : ""}
            ${meta.reasoning_present === false ? `<span class="pill pill-emerald">reasoning=off</span>` : ""}
          </div>`
        : "";

      const breakdownHtml = breakdown.length
        ? breakdown.map(item => `
            <div style="padding:8px 10px;background:#ffffff;border:1px solid var(--border);border-radius:7px;margin-top:6px;">
              <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                <strong>AS ${esc(item.as_dst)} &middot; <span class="mono">${esc(item.net_dst)}</span></strong>
                <span>${fmtBytes(item.total_bytes ?? item.bytes)} (${fmtNum(item.total_packets ?? item.packets)} pkts)</span>
              </div>
              <div style="font-size:12px;color:var(--text-muted);margin-top:4px;">
                Paths: <span class="mono">${esc((item.as_paths || []).join(" | ") || "--")}</span> &middot;
                Comms: <span class="mono">${esc((item.communities || []).join(", ") || "--")}</span> &middot;
                LP: <span class="mono">${esc((item.local_prefs || []).join(", ") || "--")}</span>
              </div>
            </div>`).join("")
        : `<div style="color:var(--text-muted);">No breakdown entries returned.</div>`;

      const beforeObj = ps.before || {};
      const afterObj = ps.after || {};

      cardsEl.innerHTML = `${metaBarHtml}
        <div class="qa-grid">
          <div class="qa-card">
            <div class="qa-q">Q1 &middot; Top Destination AS &amp; Prefix</div>
            <div class="qa-body">
              <div style="font-size:18px;font-weight:700;margin-bottom:6px;">
                AS ${esc(td.as_dst ?? "--")} &mdash; <span class="mono">${esc(td.net_dst ?? "--")}</span>
              </div>
              <div class="qa-kv">
                <span class="pill pill-blue">${fmtBytes(td.bytes)} (${fmtNum(td.bytes)} B)</span>
                <span class="pill">${fmtNum(td.packets)} packets</span>
                <span class="pill pill-emerald">${esc(td.byte_share_pct ?? "--")}% byte share</span>
              </div>
            </div>
          </div>

          <div class="qa-card">
            <div class="qa-q">Q2 &middot; AS-Path &amp; Community Breakdown</div>
            <div class="qa-body">${breakdownHtml}</div>
          </div>

          <div class="qa-card">
            <div class="qa-q">Q3 &middot; BGP Policy Shift Detection</div>
            <div class="qa-body">
              <div style="margin-bottom:6px;">
                <span class="pill ${ps.detected ? "pill-emerald" : "pill-amber"}">${ps.detected ? "Shift Detected" : "Not Detected"}</span>
                ${ps.affected_prefix ? `<span class="code-chip" style="margin-left:6px;">${esc(ps.affected_prefix)}</span>` : ""}
                ${ps.affected_as ? `<span class="pill" style="margin-left:4px;">AS ${esc(ps.affected_as)}</span>` : ""}
              </div>
              <div style="font-size:12.5px;color:var(--text-secondary);margin-bottom:6px;">
                <strong>Before:</strong> path <span class="mono">${esc(beforeObj.as_path ?? "--")}</span>, LP <span class="mono">${esc(beforeObj.local_pref ?? "--")}</span>, comm <span class="mono">${esc(beforeObj.comms ?? "--")}</span><br/>
                <strong>After:</strong> path <span class="mono">${esc(afterObj.as_path ?? "--")}</span>, LP <span class="mono">${esc(afterObj.local_pref ?? "--")}</span>, comm <span class="mono">${esc(afterObj.comms ?? "--")}</span>
              </div>
              <div style="font-size:12.5px;color:var(--text-muted);">${esc(ps.change_summary || "")}</div>
            </div>
          </div>

          <div class="qa-card">
            <div class="qa-q">Q4 &middot; Traffic Engineering Recommendation</div>
            <div class="qa-body">
              <div style="font-weight:700;margin-bottom:6px;">${esc(te.recommended_action || (typeof te === "string" ? te : "--"))}</div>
              <div class="qa-kv" style="margin-bottom:6px;">
                ${te.target_prefix ? `<span class="code-chip">Target: ${esc(te.target_prefix)}</span>` : ""}
                ${te.target_as ? `<span class="pill pill-indigo">AS ${esc(te.target_as)}</span>` : ""}
              </div>
              <div style="font-size:12.5px;color:var(--text-secondary);">${esc(te.rationale || "")}</div>
            </div>
          </div>
        </div>`;
    }

    // Judge Scorecard
    if (!data || !data.judge_available || !data.judge) {
      judgeBadge.className = "pill";
      judgeBadge.textContent = "No scorecard";
      judgeSummaryBox.className = "judge-summary empty";
      judgeSummaryBox.textContent = "No deterministic judge scorecard found yet (data/latest_judge.json).";
      judgeTableWrap.style.display = "none";
      rawJudgePre.textContent = "{}";
      return;
    }

    const j = data.judge;
    rawJudgePre.textContent = JSON.stringify(j, null, 2);

    const checks = Array.isArray(j.checks) ? j.checks : [];
    const passed = j.passed_checks ?? checks.filter(c => c.passed === true).length;
    const total = j.total_checks ?? checks.length;
    const mismatches = Array.isArray(j.mismatches) ? j.mismatches.length : (total - passed);
    const overallPass = Boolean(j.overall_pass ?? (total > 0 && passed === total));
    const pct = total > 0 ? Math.round((passed / total) * 100) : 0;

    judgeBadge.className = overallPass ? "pill pill-emerald" : "pill pill-red";
    judgeBadge.textContent = `${overallPass ? "PASS" : "FAIL"} · ${passed}/${total} (${pct}%)`;

    judgeSummaryBox.className = overallPass ? "judge-summary" : "judge-summary fail";
    const runsInfo = (j.runs_requested !== undefined)
      ? ` &middot; Runs: ${j.runs_passed ?? 0}/${j.runs_requested} passed`
      : "";
    const nt = j.negative_test;
    const negInfo = (nt && nt.executed)
      ? ` &middot; Negative test: ${nt.cases_passed}/${nt.cases_total} corruptions caught (${nt.all_caught ? "PASS" : "FAIL"})`
      : "";
    judgeSummaryBox.innerHTML = `
      <span>${overallPass ? "ALL DETERMINISTIC CHECKS PASSED" : "DETERMINISTIC CHECKS FAILED"} &mdash; ${passed}/${total} checks (${pct}%), ${mismatches} mismatches${runsInfo}${negInfo}</span>
      <span class="mono" style="font-size:12px;">${esc(j.generated_at || data.judge_updated_at || "")}</span>`;

    if (checks.length) {
      judgeTableWrap.style.display = "block";
      judgeTableBody.innerHTML = checks.map(c => {
        const isPass = c.passed === true || String(c.status || "").toUpperCase() === "PASS";
        const idLabel = c.id || c.name || c.check || "check";
        const catLabel = c.category || "--";
        const expVal = typeof c.expected === "object" ? JSON.stringify(c.expected) : String(c.expected ?? "--");
        const actVal = typeof c.actual === "object" ? JSON.stringify(c.actual) : String(c.actual ?? "--");
        const detail = c.detail || "";
        return `
          <tr>
            <td class="mono" style="font-weight:600;color:var(--text-primary);">${esc(idLabel)}</td>
            <td><span class="pill">${esc(catLabel)}</span></td>
            <td class="mono" style="font-size:12px;">${esc(expVal)}</td>
            <td class="mono" style="font-size:12px;">${esc(actVal)}</td>
            <td style="font-size:12.5px;color:var(--text-muted);">${esc(detail)}</td>
            <td><span class="pill ${isPass ? "pill-emerald" : "pill-red"}">${isPass ? "PASS" : "FAIL"}</span></td>
          </tr>`;
      }).join("");
    } else {
      judgeTableWrap.style.display = "none";
    }
  }

  async function refreshAll() {
    try {
      const [mRes, aRes] = await Promise.all([
        fetch("/api/metrics", { cache: "no-store" }),
        fetch("/api/analyst", { cache: "no-store" }),
      ]);
      if (mRes.ok) {
        renderMetrics(await mRes.json());
      }
      if (aRes.ok) {
        renderAnalyst(await aRes.json());
      }
    } catch (err) {
      const pill = document.getElementById("statusPill");
      pill.className = "status-pill err";
      document.getElementById("statusText").textContent = "Disconnected";
    }
  }

  async function runAnalystLive() {
    const btn = document.getElementById("runAnalystBtn");
    btn.disabled = true;
    const orig = btn.textContent;
    btn.textContent = "Running Qwen Analyst...";
    try {
      const res = await fetch("/api/analyst/run", { method: "POST" });
      const data = await res.json();
      if (res.ok && data.ok) {
        renderAnalyst(data);
        showBanner(`Qwen4-35B-A3B Traffic Analyst & deterministic judge completed in ${data.duration_sec}s.`, "success");
      } else {
        showBanner(data.error || "Analyst run returned an error.", "error");
        await refreshAll();
      }
    } catch (err) {
      showBanner("Failed to reach /api/analyst/run.", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = orig;
    }
  }

  function setupEvents() {
    document.getElementById("refreshBtn").addEventListener("click", refreshAll);
    document.getElementById("runAnalystBtn").addEventListener("click", runAnalystLive);
    document.getElementById("bgpFilterInput").addEventListener("input", renderBgpTable);

    document.querySelectorAll("thead th.sortable").forEach(th => {
      th.addEventListener("click", () => {
        const col = th.getAttribute("data-sort");
        if (sortCol === col) {
          sortDir = sortDir === "asc" ? "desc" : "asc";
        } else {
          sortCol = col;
          sortDir = "desc";
        }
        renderBgpTable();
      });
    });

    const toggle = document.getElementById("autoRefreshToggle");
    const syncTimer = () => {
      if (refreshTimer) {
        clearInterval(refreshTimer);
        refreshTimer = null;
      }
      if (toggle.checked) {
        refreshTimer = setInterval(refreshAll, 10000);
      }
    };
    toggle.addEventListener("change", syncTimer);
    syncTimer();
  }

  setupEvents();
  try {
    const initEl = document.getElementById("initialState");
    if (initEl && initEl.textContent && initEl.textContent.trim().startsWith("{")) {
      const init = JSON.parse(initEl.textContent);
      if (init.metrics) renderMetrics(init.metrics);
      if (init.analyst) renderAnalyst(init.analyst);
    }
  } catch (_) {}
  refreshAll();
})();
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the light-theme dashboard and JSON API."""

    # Set by server factory
    db_path: Path
    data_dir: Path
    project_dir: Path
    bind_host: str
    bind_port: int

    def log_message(self, format: str, *args: Any) -> None:
        # Quiet, redacted access log
        msg = redact_text(format % args)
        ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        sys.stderr.write(f"[{ts}] {self.address_string()} {msg}\n")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html_body: str, status: int = HTTPStatus.OK) -> None:
        body = html_body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path

        if route in ("/", "/index.html"):
            initial_state: dict[str, Any] = {}
            try:
                initial_state["metrics"] = compute_metrics(self.db_path)
            except Exception:
                initial_state["metrics"] = None
            try:
                initial_state["analyst"] = load_analyst_payload(self.data_dir)
            except Exception:
                initial_state["analyst"] = None
            safe_json = json.dumps(initial_state, ensure_ascii=False).replace("</", "<\\/")
            self._send_html(DASHBOARD_HTML.replace("__INITIAL_STATE_JSON__", safe_json))
            return

        if route == "/api/health":
            db_exists = self.db_path.exists()
            db_readable = False
            row_count = 0
            last_updated = None
            source_relation = None
            if db_exists:
                try:
                    source_relation, rows, last_updated = load_flow_rows(self.db_path)
                    db_readable = True
                    row_count = len(rows)
                except Exception:
                    db_readable = False

            self._send_json(
                {
                    "status": "ok",
                    "service": "pmacct-bgp-flow-dashboard",
                    "bind": f"{self.bind_host}:{self.bind_port}",
                    "db_path": str(self.db_path),
                    "db_exists": db_exists,
                    "db_readable": db_readable,
                    "source_relation": source_relation,
                    "row_count": row_count,
                    "last_updated": last_updated,
                    "analysis_available": (self.data_dir / "latest_analysis.json").exists(),
                    "judge_available": (self.data_dir / "latest_judge.json").exists(),
                    "server_time_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                }
            )
            return

        if route == "/api/metrics":
            try:
                metrics = compute_metrics(self.db_path)
                self._send_json(metrics)
            except Exception as exc:
                self._send_json(
                    {"error": redact_text(f"Failed to query SQLite metrics: {exc}")},
                    status=HTTPStatus.INTERNAL_SERVER_ERROR,
                )
            return

        if route == "/api/analyst":
            self._send_json(load_analyst_payload(self.data_dir))
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/analyst/run":
            status, payload = run_analyst_and_judge(self.project_dir, self.db_path, self.data_dir)
            self._send_json(payload, status=status)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def parse_args() -> argparse.Namespace:
    default_root = Path.home() / "pmacct-bgp-flow-qwen"
    parser = argparse.ArgumentParser(
        description="Serve light-theme pmacct BGP + Flow & Qwen Traffic Analyst dashboard."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8085, help="Bind port (default: 8085)")
    parser.add_argument(
        "--db",
        default=str(default_root / "data" / "bgp_flows.db"),
        help="Path to pmacct SQLite3 database",
    )
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Directory containing latest_analysis.json and latest_judge.json (defaults to parent of --db)",
    )
    parser.add_argument(
        "--project-dir",
        default=str(default_root),
        help="Project root directory containing client/ and tests/",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    # Use absolute() (not resolve()) so symlinks like data/bgp_flows.db -> GNS3 bind-mount
    # keep data_dir anchored at ~/pmacct-bgp-flow-qwen/data!
    db_path = Path(os.path.abspath(os.path.expanduser(args.db)))
    project_dir = Path(os.path.abspath(os.path.expanduser(args.project_dir)))
    if args.data_dir:
        data_dir = Path(os.path.abspath(os.path.expanduser(args.data_dir)))
    else:
        data_dir = db_path.parent

    class ConfiguredHandler(DashboardHandler):
        pass

    ConfiguredHandler.db_path = db_path
    ConfiguredHandler.data_dir = data_dir
    ConfiguredHandler.project_dir = project_dir
    ConfiguredHandler.bind_host = args.host
    ConfiguredHandler.bind_port = args.port

    server = ThreadingHTTPServer((args.host, args.port), ConfiguredHandler)
    server.daemon_threads = True
    print(f"pmacct BGP + Flow Light-Theme Dashboard listening on http://{args.host}:{args.port} (db={db_path})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
