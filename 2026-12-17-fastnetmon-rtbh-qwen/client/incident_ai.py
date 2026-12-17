#!/usr/bin/env python3
"""DDoS RTBH Incident AI Summarizer & Deterministic Judge.

Reads raw FastNetMon + GoBGP + FRR router evidence, computes deterministic
ground-truth fields directly from the raw files, asks the local LLM for a
structured JSON incident report (with chat_template_kwargs enable_thinking=false),
and grades every factual field against deterministic ground truth.

Never prints or logs LLM_BASE_URL or LLM_API_KEY.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from llm_client import DEFAULT_ENV_PATH, LLMClient, LLMClientError  # noqa: E402


DEFAULT_EVIDENCE_DIR = Path.home() / "fn-lab" / "tests" / "e2e_evidence"
CI_HOST = "netops@192.168.122.66"
FRR_HOST = "netops@10.12.0.2"
SSH_KEY = Path.home() / ".ssh" / "id_ed25519"

SYSTEM_PROMPT = """You are a network operations incident analyst reviewing raw DDoS detection and BGP RTBH (Remote Triggered Black Hole) telemetry from a lab environment (FastNetMon Community, GoBGP, and FRR).

Your task:
Read ONLY the provided raw evidence files and return a single valid JSON object summarizing the incident. Do NOT invent values that are not present in the evidence. If a value truly cannot be determined from the evidence, use null (or [] for lists).

Return ONLY a valid JSON object matching this exact schema:
{
  "victim_ip": "<IPv4 string of the attacked host, e.g. 198.51.100.100>",
  "attack_type_protocol": "<lowercase protocol or attack type from FastNetMon, e.g. udp, tcp, icmp>",
  "peak_pps": <integer packets per second from FastNetMon attack details>,
  "peak_mbps": <number megabits per second from FastNetMon attack details>,
  "top_sources": ["<top attacking source IPv4 address(es) observed in the evidence>"],
  "action_taken": "<mitigation action taken by FastNetMon when the attack was detected, e.g. ban>",
  "bgp_prefix": "<announced RTBH CIDR prefix, e.g. 198.51.100.100/32>",
  "bgp_community": "<RFC 7999 RTBH BGP community in numeric form, e.g. 65535:666>",
  "mitigation_verified": <boolean true if router installed blackhole route AND mitigated ping to victim_ip failed (100% loss), else false>,
  "recommended_next_steps": [
    "<concrete operator next step 1>",
    "<concrete operator next step 2>",
    "<concrete operator next step 3>"
  ]
}

Strict formatting rules:
- Output ONLY raw JSON (no markdown fences, no commentary).
- peak_pps MUST be an integer (no units or commas).
- peak_mbps MUST be a JSON number (int or float, no units).
- bgp_community MUST be numeric format "65535:666" if RFC 7999 blackhole community is present (even if GoBGP/FRR renders it as the well-known name "blackhole").
- top_sources MUST list only source IPv4 addresses actually seen sending attack traffic to victim_ip in the evidence (exclude victim_ip itself).
- mitigation_verified MUST be a JSON boolean (true or false).
"""


def _read_optional(path: Path) -> str:
    if path.is_file():
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


def load_evidence_files(evidence_dir: Path) -> Dict[str, str]:
    """Load raw evidence files from evidence_dir."""
    candidates = [
        "attack_details.txt",
        "fastnetmon_events.jsonl",
        "gobgp_rib.txt",
        "frr_bgp_route.txt",
        "frr_ip_route.txt",
        "kernel_route.txt",
        "ping_baseline.txt",
        "ping_mitigated.txt",
    ]
    loaded: Dict[str, str] = {}
    for name in candidates:
        content = _read_optional(evidence_dir / name)
        if content.strip():
            loaded[name] = content
    return loaded


def collect_live_evidence(target_dir: Path, victim_ip: str = "198.51.100.100") -> Path:
    """Pull latest evidence files live from ci and frr-core via SSH."""
    target_dir.mkdir(parents=True, exist_ok=True)
    ssh_base = [
        "ssh",
        "-i",
        str(SSH_KEY),
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "BatchMode=yes",
        CI_HOST,
    ]

    def run_ci(remote_cmd: str) -> str:
        proc = subprocess.run(
            ssh_base + [remote_cmd],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return proc.stdout

    frr_ssh = f"ssh -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes {FRR_HOST}"
    files_to_pull = {
        "attack_details.txt": "cat /var/log/fastnetmon_rtbh/latest_attack.txt 2>/dev/null || true",
        "fastnetmon_events.jsonl": "cat /var/log/fastnetmon_rtbh/events.jsonl 2>/dev/null || true",
        "gobgp_rib.txt": "gobgp global rib -a ipv4 2>/dev/null || true",
        "frr_bgp_route.txt": (
            f"{frr_ssh} \"sudo vtysh -c 'show bgp ipv4 unicast {victim_ip}/32'\" 2>/dev/null || true"
        ),
        "frr_ip_route.txt": (
            f"{frr_ssh} \"sudo vtysh -c 'show ip route {victim_ip}'\" 2>/dev/null || true"
        ),
        "kernel_route.txt": (
            f"{frr_ssh} \"ip route show {victim_ip}; ip route get {victim_ip} 2>&1 || true\" 2>/dev/null || true"
        ),
    }

    for fname, cmd in files_to_pull.items():
        data = run_ci(cmd)
        if data.strip():
            (target_dir / fname).write_text(data, encoding="utf-8")
    return target_dir


def _is_valid_ipv4(text: str) -> bool:
    try:
        ipaddress.IPv4Address(text.strip())
        return True
    except ValueError:
        return False


def _parse_events_jsonl(raw_jsonl: str) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for line in raw_jsonl.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                events.append(obj)
        except json.JSONDecodeError:
            continue
    return events


def _extract_latest_ban_event(events: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    ban_events = [
        e
        for e in events
        if str(e.get("action", "")).lower() in ("ban", "attack_details")
    ]
    if ban_events:
        pure_bans = [e for e in ban_events if str(e.get("action", "")).lower() == "ban"]
        return pure_bans[-1] if pure_bans else ban_events[-1]
    return events[-1] if events else None


def _normalize_protocol(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    low = value.strip().lower()
    for proto in ("udp", "tcp", "icmp", "gre", "syn", "http", "dns"):
        if re.search(rf"\b{proto}\b", low) or low.startswith(proto):
            if proto == "syn":
                return "tcp"
            return proto
    return low


def _victim_ping_blocked(ping_mit_txt: str, victim_ip: Optional[str]) -> bool:
    """Verify victim_ip specifically suffered 100% packet loss in ping_mitigated.txt."""
    if not ping_mit_txt.strip():
        return False
    if victim_ip:
        # Look for the ping statistics section belonging specifically to victim_ip.
        pat = re.compile(
            rf"---\s*{re.escape(victim_ip)}\s+ping statistics\s*---\s*\n([^\n]+)",
            re.IGNORECASE,
        )
        m = pat.search(ping_mit_txt)
        if m:
            stats_line = m.group(1)
            return bool(
                re.search(r"\b100%\s+packet\s+loss\b", stats_line, re.IGNORECASE)
                or re.search(r"\b0\s+received\b", stats_line, re.IGNORECASE)
            )
    return bool(
        re.search(r"\b100%\s+packet\s+loss\b", ping_mit_txt, re.IGNORECASE)
        or re.search(r"\b0\s+received\b", ping_mit_txt, re.IGNORECASE)
    )


def parse_ground_truth(evidence: Dict[str, str]) -> Dict[str, Any]:
    """Deterministically parse all 9 factual fields from raw evidence files."""
    attack_txt = evidence.get("attack_details.txt", "")
    events = _parse_events_jsonl(evidence.get("fastnetmon_events.jsonl", ""))
    latest_event = _extract_latest_ban_event(events)
    gobgp_txt = evidence.get("gobgp_rib.txt", "")
    frr_bgp_txt = evidence.get("frr_bgp_route.txt", "")
    frr_ip_txt = evidence.get("frr_ip_route.txt", "")
    kernel_txt = evidence.get("kernel_route.txt", "")
    ping_mit_txt = evidence.get("ping_mitigated.txt", "")

    # 1. victim_ip
    victim_ip: Optional[str] = None
    m = re.search(r"^\s*IP\s*:\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)", attack_txt, re.MULTILINE)
    if m and _is_valid_ipv4(m.group(1)):
        victim_ip = m.group(1)
    if not victim_ip and latest_event:
        cand = str(latest_event.get("ip") or latest_event.get("victim_ip") or "").strip()
        if _is_valid_ipv4(cand):
            victim_ip = cand
    if not victim_ip:
        m = re.search(
            r"\b((?:198\.51\.100|192\.0\.2|203\.0\.113)\.[0-9]{1,3})/32\b",
            gobgp_txt + "\n" + frr_bgp_txt,
        )
        if m and _is_valid_ipv4(m.group(1)):
            victim_ip = m.group(1)

    # 2. attack_type_protocol
    attack_protocol: Optional[str] = None
    for pat in (
        r"^\s*Attack protocol\s*:\s*([A-Za-z0-9_ -]+)",
        r"^\s*Attack type\s*:\s*([A-Za-z0-9_ -]+)",
    ):
        m = re.search(pat, attack_txt, re.MULTILINE | re.IGNORECASE)
        if m:
            norm = _normalize_protocol(m.group(1))
            if norm and norm != "unknown":
                attack_protocol = norm
                break
    if not attack_protocol:
        proto_pps: Dict[str, int] = {}
        for proto in ("udp", "tcp", "icmp"):
            pm = re.search(
                rf"^\s*(?:Incoming|Outgoing)\s+{proto}\s+pps\s*:\s*(\d+)",
                attack_txt,
                re.MULTILINE | re.IGNORECASE,
            )
            if pm:
                proto_pps[proto] = max(proto_pps.get(proto, 0), int(pm.group(1)))
        if proto_pps:
            best_proto, best_val = max(proto_pps.items(), key=lambda kv: kv[1])
            if best_val > 0:
                attack_protocol = best_proto
    if not attack_protocol:
        pkt_protos = Counter(
            p.lower()
            for p in re.findall(r"protocol\s*:\s*(udp|tcp|icmp)", attack_txt, re.IGNORECASE)
        )
        if pkt_protos:
            attack_protocol = pkt_protos.most_common(1)[0][0]

    # 3. peak_pps
    peak_pps: Optional[int] = None
    for pat in (
        r"^\s*Peak attack power\s*:\s*(\d+)\s*packets per second",
        r"^\s*Initial attack power\s*:\s*(\d+)\s*packets per second",
        r"^\s*Total incoming pps\s*:\s*(\d+)",
        r"^\s*Total outgoing pps\s*:\s*(\d+)",
        r"^\s*Attack power\s*:\s*(\d+)\s*pps",
    ):
        m = re.search(pat, attack_txt, re.MULTILINE | re.IGNORECASE)
        if m:
            peak_pps = int(m.group(1))
            break
    if peak_pps is None and latest_event and latest_event.get("pps") is not None:
        try:
            peak_pps = int(float(str(latest_event["pps"])))
        except ValueError:
            pass

    # 4. peak_mbps
    peak_mbps: Optional[float] = None
    for pat in (
        r"^\s*Total incoming traffic\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*mbps",
        r"^\s*Incoming\s+(?:udp|tcp|icmp)\s+traffic\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*mbps",
        r"^\s*Total outgoing traffic\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*mbps",
        r"^\s*Peak attack bandwidth\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*mbps",
    ):
        m = re.search(pat, attack_txt, re.MULTILINE | re.IGNORECASE)
        if m:
            val = float(m.group(1))
            peak_mbps = int(val) if val.is_integer() else val
            break

    # 5. top_sources (parse Attack traffic dump and Flow dump in attack_details.txt)
    src_counts: Counter[str] = Counter()
    # Pattern A: Packet dump: "10.20.0.10:47063 > 198.51.100.100:9999"
    for m in re.finditer(
        r"([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)(?::\d+)?\s*(?:>|->)\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)(?::\d+)?",
        attack_txt,
    ):
        src_ip, dst_ip = m.group(1), m.group(2)
        if _is_valid_ipv4(src_ip) and _is_valid_ipv4(dst_ip):
            if victim_ip and dst_ip == victim_ip and src_ip != victim_ip:
                src_counts[src_ip] += 1
            elif not victim_ip and src_ip != dst_ip:
                src_counts[src_ip] += 1
    # Pattern B: FastNetMon Flow dump: "198.51.100.100:9999 < 10.20.0.10:47063 1046640 bytes 840 packets"
    if not src_counts:
        for m in re.finditer(
            r"([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)(?::\d+)?\s*<\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)(?::\d+)?",
            attack_txt,
        ):
            dst_ip, src_ip = m.group(1), m.group(2)
            if _is_valid_ipv4(src_ip) and _is_valid_ipv4(dst_ip):
                if victim_ip and dst_ip == victim_ip and src_ip != victim_ip:
                    src_counts[src_ip] += 1
                elif not victim_ip and src_ip != dst_ip:
                    src_counts[src_ip] += 1
    # Pattern C: generic src_ip key/value fallback
    if not src_counts:
        for m in re.finditer(
            r"\b(?:src_ip|src|source)\s*[:= ]\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)",
            attack_txt,
            re.IGNORECASE,
        ):
            src_ip = m.group(1)
            if _is_valid_ipv4(src_ip) and src_ip != victim_ip:
                src_counts[src_ip] += 1

    top_sources: List[str] = [ip for ip, _ in src_counts.most_common(5)]

    # 6. action_taken
    action_taken: Optional[str] = None
    if latest_event and latest_event.get("action"):
        act = str(latest_event["action"]).strip().lower()
        if act in ("ban", "attack_details"):
            action_taken = "ban"
        else:
            action_taken = act
    if not action_taken:
        m = re.search(r"^\s*Action\s*:\s*([A-Za-z0-9_-]+)", attack_txt, re.MULTILINE | re.IGNORECASE)
        if m:
            action_taken = m.group(1).strip().lower()
    if not action_taken and victim_ip and f"{victim_ip}/32" in (gobgp_txt + frr_bgp_txt):
        action_taken = "ban"

    # 7. bgp_prefix
    bgp_prefix: Optional[str] = None
    combined_bgp = gobgp_txt + "\n" + frr_bgp_txt
    if victim_ip and f"{victim_ip}/32" in combined_bgp:
        bgp_prefix = f"{victim_ip}/32"
    else:
        m = re.search(r"\b([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+/32)\b", combined_bgp)
        if m:
            bgp_prefix = m.group(1)

    # 8. bgp_community
    bgp_community: Optional[str] = None
    if (
        "65535:666" in combined_bgp
        or re.search(r"\bCommunit(?:y|ies):\s*[^\n]*\bblackhole\b", combined_bgp, re.IGNORECASE)
    ):
        bgp_community = "65535:666"
    else:
        m = re.search(r"\b(\d{1,5}:\d{1,5})\b", combined_bgp)
        if m:
            bgp_community = m.group(1)

    # 9. mitigation_verified
    router_blackholed = bool(
        re.search(r"\bblackhole\b", frr_ip_txt + "\n" + kernel_txt, re.IGNORECASE)
        or re.search(r"192\.0\.2\.1", frr_bgp_txt + "\n" + frr_ip_txt)
    )
    ping_blocked = _victim_ping_blocked(ping_mit_txt, victim_ip)
    mitigation_verified = router_blackholed and ping_blocked

    return {
        "victim_ip": victim_ip,
        "attack_type_protocol": attack_protocol,
        "peak_pps": peak_pps,
        "peak_mbps": peak_mbps,
        "top_sources": top_sources,
        "action_taken": action_taken,
        "bgp_prefix": bgp_prefix,
        "bgp_community": bgp_community,
        "mitigation_verified": mitigation_verified,
        "_diagnostics": {
            "router_blackholed": router_blackholed,
            "ping_blocked": ping_blocked,
            "source_packet_counts": dict(src_counts.most_common(5)),
            "evidence_files_loaded": sorted(evidence.keys()),
        },
    }


def build_user_prompt(evidence: Dict[str, str]) -> str:
    """Assemble the raw evidence bundle into the user prompt."""
    parts = [
        "Analyze the following raw DDoS RTBH lab evidence and return ONLY the JSON incident report matching the required schema.",
        "",
    ]
    for name in (
        "attack_details.txt",
        "fastnetmon_events.jsonl",
        "gobgp_rib.txt",
        "frr_bgp_route.txt",
        "frr_ip_route.txt",
        "kernel_route.txt",
        "ping_baseline.txt",
        "ping_mitigated.txt",
    ):
        if name in evidence:
            text = evidence[name].strip()
            lines = text.splitlines()
            if len(lines) > 120:
                text = "\n".join(
                    lines[:90] + [f"... ({len(lines) - 110} lines omitted) ..."] + lines[-20:]
                )
            parts.append(f"=== FILE: {name} ===")
            parts.append(text)
            parts.append("")
    return "\n".join(parts)


def _as_float(val: Any) -> Optional[float]:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        m = re.search(r"-?\d+(?:\.\d+)?", val.replace(",", ""))
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return None
    return None


def _normalize_community(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip().lower()
    if "65535:666" in s or s == "blackhole":
        return "65535:666"
    m = re.search(r"\b(\d{1,5}:\d{1,5})\b", s)
    return m.group(1) if m else s


def _normalize_action(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip().lower()
    if s in ("ban", "rtbh", "rtbh_blackhole", "rtbh blackhole", "blackhole", "ban / rtbh blackhole"):
        return "ban"
    if "unban" in s or "withdraw" in s:
        return "unban"
    if "ban" in s and "unban" not in s:
        return "ban"
    return s


def judge_report(truth: Dict[str, Any], llm_obj: Dict[str, Any]) -> Dict[str, Any]:
    """Compare every factual field from LLM output against deterministic ground truth."""
    rows: List[Dict[str, Any]] = []
    mismatches: List[Dict[str, Any]] = []

    def record(field: str, t_val: Any, l_val: Any, passed: bool, note: str = "") -> None:
        row = {
            "field": field,
            "ground_truth": t_val,
            "llm_output": l_val,
            "verdict": "PASS" if passed else "MISMATCH",
            "note": note,
        }
        rows.append(row)
        if not passed:
            mismatches.append(row)

    # 1. victim_ip (exact match)
    t_vip = truth.get("victim_ip")
    l_vip = llm_obj.get("victim_ip")
    record(
        "victim_ip",
        t_vip,
        l_vip,
        isinstance(l_vip, str) and t_vip is not None and l_vip.strip() == t_vip,
        "exact IPv4 match" if (isinstance(l_vip, str) and l_vip.strip() == t_vip) else "IPv4 mismatch",
    )

    # 2. attack_type_protocol (normalized protocol match)
    t_proto = truth.get("attack_type_protocol")
    l_proto = llm_obj.get("attack_type_protocol")
    l_proto_norm = _normalize_protocol(str(l_proto)) if l_proto is not None else None
    proto_ok = t_proto is not None and l_proto_norm == t_proto
    record(
        "attack_type_protocol",
        t_proto,
        l_proto,
        proto_ok,
        "protocol match" if proto_ok else f"normalized={l_proto_norm!r} != {t_proto!r}",
    )

    # 3. peak_pps (exact or within 1% numeric tolerance)
    t_pps = truth.get("peak_pps")
    l_pps = llm_obj.get("peak_pps")
    l_pps_num = _as_float(l_pps)
    if t_pps is None:
        pps_ok = l_pps is None
        pps_note = "both null" if pps_ok else "ground truth null"
    elif l_pps_num is None:
        pps_ok = False
        pps_note = "non-numeric LLM value"
    elif int(round(l_pps_num)) == int(t_pps):
        pps_ok = True
        pps_note = "exact match"
    else:
        rel_err = abs(l_pps_num - float(t_pps)) / max(float(t_pps), 1.0)
        pps_ok = rel_err <= 0.01
        pps_note = f"rel_err={rel_err*100:.2f}%"
    record("peak_pps", t_pps, l_pps, pps_ok, pps_note)

    # 4. peak_mbps (exact or within 1% numeric tolerance)
    t_mbps = truth.get("peak_mbps")
    l_mbps = llm_obj.get("peak_mbps")
    l_mbps_num = _as_float(l_mbps)
    if t_mbps is None:
        mbps_ok = l_mbps is None
        mbps_note = "both null" if mbps_ok else "ground truth null"
    elif l_mbps_num is None:
        mbps_ok = False
        mbps_note = "non-numeric LLM value"
    elif abs(l_mbps_num - float(t_mbps)) < 1e-6:
        mbps_ok = True
        mbps_note = "exact match"
    else:
        rel_err = abs(l_mbps_num - float(t_mbps)) / max(float(t_mbps), 1.0)
        mbps_ok = rel_err <= 0.01
        mbps_note = f"rel_err={rel_err*100:.2f}%"
    record("peak_mbps", t_mbps, l_mbps, mbps_ok, mbps_note)

    # 5. top_sources (exact IP set match)
    t_srcs = truth.get("top_sources") or []
    l_srcs = llm_obj.get("top_sources")
    if isinstance(l_srcs, list):
        l_srcs_clean = [str(x).strip() for x in l_srcs if str(x).strip()]
        srcs_ok = set(l_srcs_clean) == set(t_srcs)
        srcs_note = "exact set match" if srcs_ok else f"set mismatch: truth={t_srcs} vs llm={l_srcs_clean}"
    else:
        srcs_ok = False
        srcs_note = "LLM output is not a list"
    record("top_sources", t_srcs, l_srcs, srcs_ok, srcs_note)

    # 6. action_taken (canonical ban/unban match)
    t_act = truth.get("action_taken")
    l_act = llm_obj.get("action_taken")
    l_act_norm = _normalize_action(l_act)
    act_ok = t_act is not None and l_act_norm == t_act
    record(
        "action_taken",
        t_act,
        l_act,
        act_ok,
        "action match" if act_ok else f"normalized={l_act_norm!r} != {t_act!r}",
    )

    # 7. bgp_prefix (exact CIDR match)
    t_pfx = truth.get("bgp_prefix")
    l_pfx = llm_obj.get("bgp_prefix")
    pfx_ok = isinstance(l_pfx, str) and t_pfx is not None and l_pfx.strip() == t_pfx
    record(
        "bgp_prefix",
        t_pfx,
        l_pfx,
        pfx_ok,
        "exact prefix match" if pfx_ok else "prefix mismatch",
    )

    # 8. bgp_community (exact 65535:666 / blackhole equivalence)
    t_comm = truth.get("bgp_community")
    l_comm = llm_obj.get("bgp_community")
    l_comm_norm = _normalize_community(l_comm)
    comm_ok = t_comm is not None and l_comm_norm == t_comm
    record(
        "bgp_community",
        t_comm,
        l_comm,
        comm_ok,
        "community match" if comm_ok else f"normalized={l_comm_norm!r} != {t_comm!r}",
    )

    # 9. mitigation_verified (strict boolean equality)
    t_mit = truth.get("mitigation_verified")
    l_mit = llm_obj.get("mitigation_verified")
    mit_ok = isinstance(l_mit, bool) and l_mit is bool(t_mit)
    record(
        "mitigation_verified",
        t_mit,
        l_mit,
        mit_ok,
        "exact boolean match" if mit_ok else "boolean mismatch",
    )

    passed_count = sum(1 for r in rows if r["verdict"] == "PASS")
    total_count = len(rows)
    return {
        "rows": rows,
        "mismatches": mismatches,
        "passed": passed_count,
        "total": total_count,
        "score_pct": round((passed_count / total_count) * 100.0, 1) if total_count else 0.0,
    }


def _fmt_cell(val: Any, width: int) -> str:
    s = json.dumps(val) if isinstance(val, (list, dict, bool)) or val is None else str(val)
    if len(s) > width:
        s = s[: width - 3] + "..."
    return s.ljust(width)


def render_scorecard(
    model: str,
    elapsed_seconds: float,
    usage: Dict[str, Any],
    evidence_dir: Path,
    judged: Dict[str, Any],
    recommended_steps: Any,
    use_color: bool = True,
) -> str:
    """Render a light-theme-friendly ASCII scorecard (dark text, no dark backgrounds)."""
    BOLD = "\033[1m" if use_color else ""
    GREEN = "\033[32m" if use_color else ""
    RED = "\033[31m" if use_color else ""
    BLUE = "\033[34m" if use_color else ""
    RESET = "\033[0m" if use_color else ""

    c1, c2, c3, c4 = 22, 24, 24, 10
    sep = f"+-{'-'*c1}-+-{'-'*c2}-+-{'-'*c3}-+-{'-'*c4}-+"
    lines: List[str] = [
        f"{BOLD}{BLUE}=== FastNetMon RTBH Incident AI Scorecard ==={RESET}",
        f"Model: {model} | Latency: {elapsed_seconds:.3f}s | Evidence: {evidence_dir}",
    ]
    if usage:
        pt = usage.get("prompt_tokens", "?")
        ct = usage.get("completion_tokens", "?")
        tt = usage.get("total_tokens", "?")
        lines.append(f"Tokens: prompt={pt}, completion={ct}, total={tt}")
    lines.append("")
    lines.append(sep)
    lines.append(
        f"| {'Field'.ljust(c1)} | {'Ground Truth'.ljust(c2)} | {'LLM Output'.ljust(c3)} | {'Verdict'.ljust(c4)} |"
    )
    lines.append(sep)
    for row in judged["rows"]:
        verdict = row["verdict"]
        color = GREEN if verdict == "PASS" else RED
        lines.append(
            f"| {_fmt_cell(row['field'], c1)} "
            f"| {_fmt_cell(row['ground_truth'], c2)} "
            f"| {_fmt_cell(row['llm_output'], c3)} "
            f"| {color}{verdict.ljust(c4)}{RESET} |"
        )
    lines.append(sep)
    score_color = GREEN if judged["passed"] == judged["total"] else RED
    lines.append(
        f"{BOLD}Score: {score_color}{judged['passed']}/{judged['total']} ({judged['score_pct']:.1f}%){RESET}"
    )

    if judged["mismatches"]:
        lines.append("")
        lines.append(f"{BOLD}{RED}Mismatches Recorded ({len(judged['mismatches'])}):{RESET}")
        for m in judged["mismatches"]:
            lines.append(
                f"  - {m['field']}: truth={m['ground_truth']!r} vs llm={m['llm_output']!r} ({m['note']})"
            )

    lines.append("")
    lines.append(f"{BOLD}Recommended Next Steps (LLM qualitative output):{RESET}")
    if isinstance(recommended_steps, list) and recommended_steps:
        for idx, step in enumerate(recommended_steps, 1):
            lines.append(f"  {idx}. {step}")
    else:
        lines.append("  (none provided)")

    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Summarize FastNetMon + GoBGP + FRR RTBH evidence with local LLM and judge deterministically."
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=DEFAULT_EVIDENCE_DIR,
        help=f"Directory containing raw evidence files (default: {DEFAULT_EVIDENCE_DIR})",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Pull latest evidence files live from ci and frr-core into --evidence-dir first.",
    )
    parser.add_argument(
        "--victim-ip",
        default="198.51.100.100",
        help="Victim IPv4 to query when using --live (default: 198.51.100.100)",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        default=DEFAULT_ENV_PATH,
        help="Path to .env file with LLM credentials (default: ~/fn-lab/.env)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional path to write full JSON result (ground truth, LLM output, scorecard).",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.0,
        help="Sampling temperature (default: 0.0)",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color codes in scorecard output.",
    )
    parser.add_argument(
        "--dry-truth-only",
        action="store_true",
        help="Only run deterministic ground-truth parser and print JSON (no LLM call).",
    )
    args = parser.parse_args(argv)

    evidence_dir = args.evidence_dir.expanduser()
    if args.live:
        collect_live_evidence(evidence_dir, victim_ip=args.victim_ip)

    if not evidence_dir.is_dir():
        print(f"ERROR: Evidence directory does not exist: {evidence_dir}", file=sys.stderr)
        return 2

    evidence = load_evidence_files(evidence_dir)
    if not evidence:
        print(f"ERROR: No evidence files found in: {evidence_dir}", file=sys.stderr)
        return 2

    ground_truth = parse_ground_truth(evidence)
    if args.dry_truth_only:
        print(json.dumps(ground_truth, indent=2))
        return 0

    user_prompt = build_user_prompt(evidence)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    try:
        client = LLMClient(env_path=args.env_file.expanduser())
        llm_res = client.chat_json(messages=messages, temperature=args.temperature)
    except LLMClientError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    llm_parsed = llm_res["parsed"]
    judged = judge_report(ground_truth, llm_parsed)

    use_color = (not args.no_color) and sys.stdout.isatty()
    scorecard_text = render_scorecard(
        model=llm_res["model"],
        elapsed_seconds=llm_res["elapsed_seconds"],
        usage=llm_res["usage"],
        evidence_dir=evidence_dir,
        judged=judged,
        recommended_steps=llm_parsed.get("recommended_next_steps"),
        use_color=use_color,
    )
    print(scorecard_text)

    if args.out:
        out_path = args.out.expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "evidence_dir": str(evidence_dir),
            "model": llm_res["model"],
            "temperature": args.temperature,
            "elapsed_seconds": llm_res["elapsed_seconds"],
            "used_response_format": llm_res["used_response_format"],
            "finish_reason": llm_res["finish_reason"],
            "usage": llm_res["usage"],
            "ground_truth": ground_truth,
            "llm_parsed": llm_parsed,
            "llm_raw_text": llm_res["raw_text"],
            "judged": judged,
        }
        out_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
