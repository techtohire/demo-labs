#!/usr/bin/env python3
"""
Export top RITA v5 beacon candidates enriched with Zeek conn/http/dns context
as a clean JSON document for AI triage (triage/triage.py).

Sources:
  1. Official RITA v5 CLI (`rita view --stdout=true --limit=<N> <dataset>`)
  2. RITA v5 ClickHouse `threat_mixtape` sub-scores (ts_score, ds_score, dur_score,
     hist_score) queried read-only from `rita-clickhouse` when available
  3. Zeek TSV logs (`conn.log`, `http.log`, `dns.log`) from `--zeek-dir`
     (default `/var/log/zeek-lab/snapshots/latest`, falling back to `/var/log/zeek-lab/live`)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
DEFAULT_DATASET = "branch_lab"
DEFAULT_ZEEK_DIRS = (
    "/var/log/zeek-lab/snapshots/latest",
    "/var/log/zeek-lab/live",
)
RITA_BIN = "/usr/local/bin/rita"


def _sudo_prefix() -> list[str]:
    if os.geteuid() == 0:
        return []
    if os.path.exists("/var/run/docker.sock") and os.access("/var/run/docker.sock", os.R_OK | os.W_OK):
        return []
    return ["sudo"]


def _run(cmd: list[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _to_float(val: str | None, default: float = 0.0) -> float:
    if val is None:
        return default
    s = str(val).strip().rstrip("%")
    if not s or s in ("-", "(empty)"):
        return default
    try:
        return float(s)
    except ValueError:
        return default


def _to_int(val: str | None, default: int = 0) -> int:
    if val is None:
        return default
    s = str(val).strip()
    if not s or s in ("-", "(empty)"):
        return default
    try:
        return int(float(s))
    except ValueError:
        return default


def _to_bool(val: str | None) -> bool:
    return str(val or "").strip().lower() in ("true", "1", "yes")


def _normalize_score(val: float) -> float:
    """Normalize RITA beacon score to 0.0..1.0."""
    if val > 1.0 and val <= 100.0:
        return round(val / 100.0, 4)
    return round(val, 4)


def get_rita_version() -> str:
    prefix = _sudo_prefix()
    res = _run([*prefix, RITA_BIN, "--version"], timeout=20)
    out = (res.stdout or res.stderr or "").strip()
    for line in out.splitlines():
        line = line.strip()
        if line and ("v5" in line or "rita" in line.lower()):
            return line
    return "v5.1.2"


def fetch_rita_csv_rows(dataset: str, limit: int = 100) -> list[dict[str, Any]]:
    prefix = _sudo_prefix()
    cmd = [*prefix, RITA_BIN, "view", "--stdout=true", f"--limit={limit}", dataset]
    res = _run(cmd, timeout=90)
    if res.returncode != 0:
        raise RuntimeError(
            f"rita view failed (rc={res.returncode}): {(res.stderr or res.stdout).strip()}"
        )

    lines = res.stdout.splitlines()
    header_idx = None
    for idx, line in enumerate(lines):
        if line.startswith("Severity,Source IP,Destination IP"):
            header_idx = idx
            break
    if header_idx is None:
        return []

    csv_text = "\n".join(lines[header_idx:])
    reader = csv.DictReader(io.StringIO(csv_text))
    rows: list[dict[str, Any]] = []
    for raw in reader:
        src = (raw.get("Source IP") or "").strip()
        dst = (raw.get("Destination IP") or "").strip()
        if not src or not dst:
            continue
        pps_raw = (raw.get("Port:Proto:Service") or "").strip()
        pps = [x.strip() for x in pps_raw.split(",") if x.strip()]
        mod_raw = (raw.get("Modifiers") or "").strip()
        mods = [x.strip() for x in mod_raw.split(",") if x.strip()]
        rows.append(
            {
                "src_ip": src,
                "dst_ip": dst,
                "fqdn": (raw.get("FQDN") or "").strip(),
                "severity": (raw.get("Severity") or "none").strip().lower(),
                "beacon_score": _normalize_score(_to_float(raw.get("Beacon Score"))),
                "strobe": _to_bool(raw.get("Strobe")),
                "total_duration": round(_to_float(raw.get("Total Duration")), 3),
                "long_conn_score": _normalize_score(_to_float(raw.get("Long Connection Score"))),
                "subdomains": _to_int(raw.get("Subdomains")),
                "c2_over_dns_score": _normalize_score(_to_float(raw.get("C2 Over DNS Score"))),
                "threat_intel": _to_bool(raw.get("Threat Intel")),
                "prevalence": round(_to_float(raw.get("Prevalence")), 4),
                "first_seen": (raw.get("First Seen") or "").strip(),
                "missing_host_header": _to_bool(raw.get("Missing Host Header")),
                "connection_count": _to_int(raw.get("Connection Count")),
                "total_bytes": _to_int(raw.get("Total Bytes")),
                "port_proto_service": pps,
                "modifiers": mods,
            }
        )
    return rows


def fetch_clickhouse_subscores(
    dataset: str,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """
    Query ClickHouse `threat_mixtape` for granular beacon sub-scores
    (ts_score, ds_score, dur_score, hist_score, strobe_score) and `server_ips`
    (which RITA v5 uses for HTTP/SNI beacons where `dst` is `::`).
    Keyed by `(src_ip, dst_ip, fqdn)`.
    """
    prefix = _sudo_prefix()
    # Validate dataset name strictly to prevent SQL injection (RITA enforces [a-z0-9_]).
    if not all(c.islower() or c.isdigit() or c == "_" for c in dataset):
        return {}

    query = (
        "SELECT "
        "replaceRegexpOne(IPv6NumToString(src), '^::ffff:', '') AS src_ip, "
        "replaceRegexpOne(IPv6NumToString(dst), '^::ffff:', '') AS dst_ip, "
        "fqdn, "
        "arrayDistinct(arrayFilter(x -> x != '' AND x != '::', "
        "  arrayMap(ip -> replaceRegexpOne(IPv6NumToString(ip), '^::ffff:', ''), "
        "    flatten(groupArray(server_ips))))) AS server_ips, "
        "max(beacon_score) AS beacon_score, "
        "max(ts_score) AS ts_score, "
        "max(ds_score) AS ds_score, "
        "max(dur_score) AS dur_score, "
        "max(hist_score) AS hist_score, "
        "max(strobe_score) AS strobe_score "
        "FROM threat_mixtape t "
        "INNER JOIN ("
        "  SELECT hash, argMax(import_id, last_seen) AS import_id, max(last_seen) AS max_last_seen "
        "  FROM threat_mixtape GROUP BY hash"
        ") x ON t.hash = x.hash AND t.last_seen = x.max_last_seen AND t.import_id = x.import_id "
        "GROUP BY src_ip, dst_ip, fqdn "
        "FORMAT JSONEachRow"
    )
    cmd = [
        *prefix,
        "docker",
        "exec",
        "rita-clickhouse",
        "clickhouse-client",
        f"--database={dataset}",
        "--query",
        query,
    ]
    res = _run(cmd, timeout=30)
    if res.returncode != 0:
        return {}

    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        src_ip = str(obj.get("src_ip", "")).strip()
        dst_ip = str(obj.get("dst_ip", "")).strip()
        fqdn = str(obj.get("fqdn", "")).strip()
        if not src_ip:
            continue
        server_ips = [str(x).strip() for x in (obj.get("server_ips") or []) if str(x).strip()]
        out[(src_ip, dst_ip, fqdn)] = {
            "server_ips": server_ips,
            "ts_score": round(float(obj["ts_score"]), 4) if obj.get("ts_score") is not None else None,
            "ds_score": round(float(obj["ds_score"]), 4) if obj.get("ds_score") is not None else None,
            "dur_score": round(float(obj["dur_score"]), 4) if obj.get("dur_score") is not None else None,
            "hist_score": round(float(obj["hist_score"]), 4) if obj.get("hist_score") is not None else None,
            "strobe_score": round(float(obj["strobe_score"]), 4) if obj.get("strobe_score") is not None else None,
        }
    return out


def parse_zeek_tsv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    fields: list[str] = []
    sep = "\t"
    unset_field = "-"
    empty_field = "(empty)"
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8", errors="replace") as fin:
        for line in fin:
            line = line.rstrip("\r\n")
            if not line:
                continue
            if line.startswith("#"):
                if line.startswith("#separator"):
                    parts = line.split(" ", 1)
                    if len(parts) == 2 and parts[1] == r"\x09":
                        sep = "\t"
                elif line.startswith("#unset_field"):
                    parts = line.split(sep, 1)
                    if len(parts) == 2:
                        unset_field = parts[1]
                elif line.startswith("#empty_field"):
                    parts = line.split(sep, 1)
                    if len(parts) == 2:
                        empty_field = parts[1]
                elif line.startswith("#fields"):
                    fields = line.split(sep)[1:]
                continue
            if not fields:
                continue
            vals = line.split(sep)
            if len(vals) != len(fields):
                continue
            rec: dict[str, str] = {}
            for k, v in zip(fields, vals):
                if v == unset_field or v == empty_field:
                    rec[k] = ""
                else:
                    rec[k] = v
            rows.append(rec)
    return rows


def _num_stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"total": 0, "min": None, "median": None, "max": None}
    return {
        "total": int(round(sum(values))),
        "min": int(round(min(values))),
        "median": int(round(statistics.median(values))),
        "max": int(round(max(values))),
    }


def _interval_stats(timestamps: list[float]) -> dict[str, Any]:
    ts_sorted = sorted(timestamps)
    deltas = [round(ts_sorted[i + 1] - ts_sorted[i], 3) for i in range(len(ts_sorted) - 1)]
    if not deltas:
        return {
            "count": 0,
            "min": None,
            "median": None,
            "mean": None,
            "max": None,
            "stdev": None,
            "mad": None,
        }
    med = statistics.median(deltas)
    abs_devs = [abs(d - med) for d in deltas]
    return {
        "count": len(deltas),
        "min": round(min(deltas), 3),
        "median": round(med, 3),
        "mean": round(statistics.mean(deltas), 3),
        "max": round(max(deltas), 3),
        "stdev": round(statistics.stdev(deltas), 3) if len(deltas) >= 2 else 0.0,
        "mad": round(statistics.median(abs_devs), 3),
    }


def _summarize_conn_records(recs: list[dict[str, str]]) -> dict[str, Any]:
    if not recs:
        return {
            "count": 0,
            "first_ts": None,
            "last_ts": None,
            "span_seconds": 0.0,
            "dst_ports": [],
            "protos": [],
            "services": [],
            "conn_states": {},
            "interval_seconds": _interval_stats([]),
            "orig_bytes": _num_stats([]),
            "resp_bytes": _num_stats([]),
        }
    ts_list = [_to_float(r.get("ts"), -1.0) for r in recs]
    ts_list = [t for t in ts_list if t > 0]
    ports = sorted({_to_int(r.get("id.resp_p")) for r in recs if r.get("id.resp_p")})
    protos = sorted({r.get("proto", "") for r in recs if r.get("proto")})
    services = sorted({r.get("service", "") for r in recs if r.get("service")})
    states = Counter(r.get("conn_state", "UNKNOWN") or "UNKNOWN" for r in recs)
    orig_bytes = [_to_float(r.get("orig_ip_bytes") or r.get("orig_bytes"), 0.0) for r in recs]
    resp_bytes = [_to_float(r.get("resp_ip_bytes") or r.get("resp_bytes"), 0.0) for r in recs]
    return {
        "count": len(recs),
        "first_ts": round(min(ts_list), 3) if ts_list else None,
        "last_ts": round(max(ts_list), 3) if ts_list else None,
        "span_seconds": round(max(ts_list) - min(ts_list), 2) if len(ts_list) >= 2 else 0.0,
        "dst_ports": ports,
        "protos": protos,
        "services": services,
        "conn_states": dict(states.most_common()),
        "interval_seconds": _interval_stats(ts_list),
        "orig_bytes": _num_stats(orig_bytes),
        "resp_bytes": _num_stats(resp_bytes),
    }


def _summarize_http_records(recs: list[dict[str, str]]) -> dict[str, Any]:
    if not recs:
        return {
            "request_count": 0,
            "methods": {},
            "hosts": [],
            "user_agents": [],
            "status_codes": {},
            "sample_uris": [],
            "unique_uri_count": 0,
            "response_body_len_min": None,
            "response_body_len_median": None,
            "response_body_len_max": None,
        }
    methods = Counter(r.get("method", "") for r in recs if r.get("method"))
    hosts = Counter(r.get("host", "") for r in recs if r.get("host"))
    uas = Counter(r.get("user_agent", "") for r in recs if r.get("user_agent"))
    codes = Counter(r.get("status_code", "") for r in recs if r.get("status_code"))
    unique_uris: list[str] = []
    seen_uris: set[str] = set()
    for r in recs:
        u = r.get("uri", "")
        if u and u not in seen_uris:
            seen_uris.add(u)
            unique_uris.append(u)
    body_lens = [_to_int(r.get("response_body_len")) for r in recs if r.get("response_body_len") != ""]
    return {
        "request_count": len(recs),
        "methods": dict(methods.most_common()),
        "hosts": [h for h, _ in hosts.most_common(5)],
        "user_agents": [ua for ua, _ in uas.most_common(5)],
        "status_codes": dict(codes.most_common()),
        "sample_uris": unique_uris[:5],
        "unique_uri_count": len(unique_uris),
        "response_body_len_min": min(body_lens) if body_lens else None,
        "response_body_len_median": int(round(statistics.median(body_lens))) if body_lens else None,
        "response_body_len_max": max(body_lens) if body_lens else None,
    }


def load_zeek_logs(
    zeek_dir: Path,
) -> tuple[
    dict[str, Any],
    dict[tuple[str, str], list[dict[str, str]]],
    dict[tuple[str, str], list[dict[str, str]]],
    list[dict[str, str]],
]:
    conn_rows = parse_zeek_tsv(zeek_dir / "conn.log")
    http_rows = parse_zeek_tsv(zeek_dir / "http.log")
    dns_rows = parse_zeek_tsv(zeek_dir / "dns.log")

    all_ts = [_to_float(r.get("ts"), -1.0) for r in conn_rows]
    all_ts = [t for t in all_ts if t > 0]
    capture_window = {
        "first_ts": round(min(all_ts), 3) if all_ts else None,
        "last_ts": round(max(all_ts), 3) if all_ts else None,
        "duration_seconds": round(max(all_ts) - min(all_ts), 2) if len(all_ts) >= 2 else 0.0,
        "total_conn_records": len(conn_rows),
        "total_http_records": len(http_rows),
        "total_dns_records": len(dns_rows),
    }

    conn_by_pair: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for r in conn_rows:
        src, dst = r.get("id.orig_h", ""), r.get("id.resp_h", "")
        if src and dst:
            conn_by_pair[(src, dst)].append(r)

    http_by_pair: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for r in http_rows:
        src, dst = r.get("id.orig_h", ""), r.get("id.resp_h", "")
        if src and dst:
            http_by_pair[(src, dst)].append(r)

    return capture_window, conn_by_pair, http_by_pair, dns_rows


def _parse_rita_ports(port_proto_service: list[str]) -> set[int]:
    ports: set[int] = set()
    for item in port_proto_service:
        first = item.split(":", 1)[0].strip()
        if first.isdigit():
            ports.add(int(first))
    return ports


def _resolve_dst_ip(
    src_ip: str,
    raw_dst_ip: str,
    fqdn: str,
    server_ips: list[str],
    http_by_pair: dict[tuple[str, str], list[dict[str, str]]],
    dns_rows: list[dict[str, str]],
) -> str:
    """Resolve real destination IPv4 when RITA v5 aggregates HTTP/SNI rows with dst='::'."""
    if raw_dst_ip and raw_dst_ip not in ("::", "0.0.0.0", "-"):
        return raw_dst_ip
    for ip in server_ips:
        if ip and ip not in ("::", "0.0.0.0"):
            return ip
    fqdn_lower = fqdn.lower()
    fqdn_host = fqdn_lower.split(":", 1)[0]
    # Match from Zeek http.log
    for (s_ip, d_ip), recs in http_by_pair.items():
        if s_ip != src_ip:
            continue
        for r in recs:
            h = (r.get("host") or "").strip().lower()
            if h and (h == fqdn_lower or h.split(":", 1)[0] == fqdn_host):
                return d_ip
    # Fallback: match from Zeek dns.log
    if fqdn_host:
        for r in dns_rows:
            if r.get("id.orig_h") != src_ip:
                continue
            if (r.get("query") or "").strip().lower() == fqdn_host:
                for ans in r.get("answers", "").split(","):
                    ans = ans.strip()
                    if ans and "." in ans:
                        return ans
    return raw_dst_ip


def summarize_dns_for_pair(
    dns_rows: list[dict[str, str]], src_ip: str, dst_ip: str, fqdn_hint: str
) -> dict[str, Any]:
    matched: list[dict[str, str]] = []
    for r in dns_rows:
        if r.get("id.orig_h") != src_ip:
            continue
        answers = [a.strip() for a in r.get("answers", "").split(",") if a.strip()]
        query = r.get("query", "").strip()
        if dst_ip in answers or (fqdn_hint and query.lower() == fqdn_hint.lower()):
            matched.append(r)

    queries = Counter(r.get("query", "") for r in matched if r.get("query"))
    qtypes = Counter(r.get("qtype_name", "") for r in matched if r.get("qtype_name"))
    rcodes = Counter(r.get("rcode_name", "") for r in matched if r.get("rcode_name"))
    resolved: list[str] = []
    seen_ans: set[str] = set()
    for r in matched:
        for a in r.get("answers", "").split(","):
            a = a.strip()
            if a and a not in seen_ans:
                seen_ans.add(a)
                resolved.append(a)

    return {
        "query_count": len(matched),
        "queries": [q for q, _ in queries.most_common(5)],
        "qtypes": [qt for qt, _ in qtypes.most_common(5)],
        "rcodes": dict(rcodes.most_common()),
        "resolved_answers": resolved[:10],
    }


def resolve_zeek_dir(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit)
        if not p.is_dir():
            raise FileNotFoundError(f"Zeek log directory not found: {p}")
        return p.resolve()
    for candidate in DEFAULT_ZEEK_DIRS:
        p = Path(candidate)
        if p.is_dir() and (p / "conn.log").is_file():
            return p.resolve()
    raise FileNotFoundError(f"No Zeek conn.log found in any default dir: {DEFAULT_ZEEK_DIRS}")


def build_export(dataset: str, zeek_dir: Path, top: int, min_score: float) -> dict[str, Any]:
    rita_rows = fetch_rita_csv_rows(dataset=dataset, limit=max(100, top * 3))
    subscores = fetch_clickhouse_subscores(dataset=dataset)
    capture_window, conn_by_pair, http_by_pair, dns_rows = load_zeek_logs(zeek_dir)

    candidates: list[dict[str, Any]] = []
    for row in rita_rows:
        if row["beacon_score"] < min_score:
            continue
        sub = subscores.get((row["src_ip"], row["dst_ip"], row["fqdn"]), {})
        server_ips: list[str] = sub.get("server_ips") or []
        resolved_dst_ip = _resolve_dst_ip(
            src_ip=row["src_ip"],
            raw_dst_ip=row["dst_ip"],
            fqdn=row["fqdn"],
            server_ips=server_ips,
            http_by_pair=http_by_pair,
            dns_rows=dns_rows,
        )
        pair = (row["src_ip"], resolved_dst_ip)
        rita_ports = _parse_rita_ports(row["port_proto_service"])

        pair_conn_recs = conn_by_pair.get(pair, [])
        if rita_ports and pair_conn_recs:
            filtered = [r for r in pair_conn_recs if _to_int(r.get("id.resp_p")) in rita_ports]
            if filtered:
                pair_conn_recs = filtered
        zeek_conn = _summarize_conn_records(pair_conn_recs)

        pair_http_recs = http_by_pair.get(pair, [])
        if row["fqdn"] and pair_http_recs:
            fqdn_l = row["fqdn"].lower()
            fqdn_h = fqdn_l.split(":", 1)[0]
            filtered_http = [
                r
                for r in pair_http_recs
                if (r.get("host") or "").strip().lower() in (fqdn_l, fqdn_h)
                or (r.get("host") or "").strip().lower().split(":", 1)[0] == fqdn_h
            ]
            if filtered_http:
                pair_http_recs = filtered_http
        zeek_http = _summarize_http_records(pair_http_recs)

        fqdn_clean = row["fqdn"].split(":", 1)[0] if row["fqdn"] else ""
        zeek_dns = summarize_dns_for_pair(dns_rows, row["src_ip"], resolved_dst_ip, fqdn_clean)

        fqdn = row["fqdn"]
        if not fqdn and zeek_dns["queries"]:
            fqdn = zeek_dns["queries"][0]
        if not fqdn and zeek_http["hosts"]:
            fqdn = zeek_http["hosts"][0].split(":", 1)[0]

        conn_count = row["connection_count"] or zeek_conn["count"]
        avg_bytes = (
            round(row["total_bytes"] / conn_count, 2)
            if conn_count > 0 and row["total_bytes"] > 0
            else None
        )

        candidates.append(
            {
                "src_ip": row["src_ip"],
                "dst_ip": resolved_dst_ip,
                "fqdn": fqdn,
                "beacon_score": row["beacon_score"],
                "connection_count": conn_count,
                "total_bytes": row["total_bytes"],
                "avg_bytes": avg_bytes,
                "ts_score": sub.get("ts_score"),
                "ds_score": sub.get("ds_score"),
                "dur_score": sub.get("dur_score"),
                "hist_score": sub.get("hist_score"),
                "interval_stats": zeek_conn["interval_seconds"],
                "rita": {
                    "severity": row["severity"],
                    "raw_dst_ip": row["dst_ip"],
                    "server_ips": server_ips,
                    "beacon_score": row["beacon_score"],
                    "ts_score": sub.get("ts_score"),
                    "ds_score": sub.get("ds_score"),
                    "dur_score": sub.get("dur_score"),
                    "hist_score": sub.get("hist_score"),
                    "strobe": row["strobe"],
                    "strobe_score": sub.get("strobe_score", 0.0),
                    "long_conn_score": row["long_conn_score"],
                    "c2_over_dns_score": row["c2_over_dns_score"],
                    "threat_intel": row["threat_intel"],
                    "prevalence": row["prevalence"],
                    "first_seen": row["first_seen"],
                    "missing_host_header": row["missing_host_header"],
                    "connection_count": row["connection_count"],
                    "total_bytes": row["total_bytes"],
                    "total_duration": row["total_duration"],
                    "port_proto_service": row["port_proto_service"],
                    "modifiers": row["modifiers"],
                },
                "zeek_conn": zeek_conn,
                "zeek_http": zeek_http,
                "zeek_dns": zeek_dns,
            }
        )

    candidates.sort(
        key=lambda c: (c["rita"]["beacon_score"], c["rita"]["connection_count"]),
        reverse=True,
    )
    candidates = candidates[:top]

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset": dataset,
        "zeek_log_dir": str(zeek_dir),
        "rita_version": get_rita_version(),
        "capture_window": capture_window,
        "candidates": candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export RITA v5 top beacon candidates enriched with Zeek conn/http/dns context as JSON."
    )
    parser.add_argument("--dataset", default=DEFAULT_DATASET, help="RITA v5 ClickHouse dataset name")
    parser.add_argument(
        "--zeek-dir",
        default=None,
        help="Path to Zeek TSV logs directory (default: /var/log/zeek-lab/snapshots/latest or live)",
    )
    parser.add_argument("--top", type=int, default=10, help="Maximum number of candidates to export")
    parser.add_argument("--min-score", type=float, default=0.0, help="Minimum beacon_score filter (0.0..1.0)")
    parser.add_argument("--out", default=None, help="Output JSON file path (prints to stdout if omitted)")
    parser.add_argument("--compact", action="store_true", help="Emit single-line compact JSON")
    args = parser.parse_args()

    try:
        zeek_dir = resolve_zeek_dir(args.zeek_dir)
        payload = build_export(
            dataset=args.dataset,
            zeek_dir=zeek_dir,
            top=args.top,
            min_score=args.min_score,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    text = json.dumps(payload, indent=None if args.compact else 2) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"[rita_export] Wrote {len(payload['candidates'])} candidates to {out_path}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
