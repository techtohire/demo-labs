#!/home/demo/multivendor-onboarding-lab/.venv/bin/python
"""Autonomous SOC Detection & Unlicensed PA-VM Automatic Remediation Agent.

Correlates Zeek 9 (conn.log + http.log) & Suricata 8 (eve.json) from a live GNS3 tap,
triages via free Colab GPU Ollama (127.0.0.1:11435, qwen3:14b), enforces 3 deterministic
safety gates (allowlist, dual-sensor corroboration, AI confidence >= 85), and pushes
unlicensed PAN-OS XML API deny policies automatically with zero manual approval.
"""
from __future__ import annotations

import argparse
import datetime as dt
import ipaddress
import json
import os
import re
import ssl
import statistics
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

BASE = Path.home() / "zeek-suricata-autoremediation-lab"
ZEEK_DIR = BASE / "logs" / "zeek_live"
SURI_EVE = BASE / "logs" / "suricata_live" / "eve.json"
STATE = BASE / "state" / "last_remediation.json"
AUDIT = BASE / "state" / "remediation_audit.jsonl"
COLAB_URL = "http://127.0.0.1:11435/api/chat"
PROTECTED_NETS = ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.10/32")
MIN_AI_CONFIDENCE = 85
MIN_SURICATA_ALERTS = 3
RULE_NAME = "deny-soc-auto-c2-remediation"
GROUP_NAME = "grp-soc-auto-remediated"


def _load_env() -> None:
    for p in (Path.home() / "multivendor-onboarding-lab" / ".env",
              Path.home() / "netbox-panos-lab" / ".panos_env"):
        if not p.exists():
            continue
        for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            if ln.startswith("export "):
                ln = ln[7:]
            k, v = ln.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _is_protected(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return any(addr in ipaddress.ip_network(net) for net in PROTECTED_NETS)


def parse_zeek(zeek_dir: Path = ZEEK_DIR) -> list[dict]:
    flows: dict[tuple, list[float]] = defaultdict(list)
    http_meta: dict[tuple, dict] = defaultdict(lambda: {"uris": set(), "uas": set()})
    conn_p = zeek_dir / "conn.log"
    if conn_p.exists():
        for ln in conn_p.read_text(encoding="utf-8").splitlines():
            if not ln.startswith("{"):
                continue
            row = json.loads(ln)
            key = (row.get("id.orig_h"), row.get("id.resp_h"), row.get("id.resp_p"))
            flows[key].append(float(row.get("ts", 0.0)))
    http_p = zeek_dir / "http.log"
    if http_p.exists():
        for ln in http_p.read_text(encoding="utf-8").splitlines():
            if not ln.startswith("{"):
                continue
            row = json.loads(ln)
            key = (row.get("id.orig_h"), row.get("id.resp_h"), row.get("id.resp_p"))
            if row.get("uri"):
                http_meta[key]["uris"].add(row["uri"].split("?")[0])
            if row.get("user_agent"):
                http_meta[key]["uas"].add(row["user_agent"])
    summary = []
    for (src, dst, port), ts_list in sorted(flows.items()):
        ts_list.sort()
        gaps = [round(ts_list[i + 1] - ts_list[i], 3) for i in range(len(ts_list) - 1)]
        mean_gap = round(statistics.mean(gaps), 3) if gaps else 0.0
        jitter = round(statistics.stdev(gaps), 3) if len(gaps) > 1 else 0.0
        periodic = len(ts_list) >= 4 and mean_gap > 0 and jitter < 0.5
        summary.append({
            "src_ip": src, "dst_ip": dst, "dst_port": port, "connections": len(ts_list),
            "mean_interval_sec": mean_gap, "jitter_std_sec": jitter,
            "beacon_candidate": periodic,
            "uris": sorted(http_meta[(src, dst, port)]["uris"]),
            "user_agents": sorted(http_meta[(src, dst, port)]["uas"]),
        })
    return summary


def parse_suricata(eve_path: Path = SURI_EVE) -> list[dict]:
    alerts = []
    if not eve_path.exists():
        return alerts
    for ln in eve_path.read_text(encoding="utf-8").splitlines():
        if not ln.startswith("{"):
            continue
        row = json.loads(ln)
        if row.get("event_type") != "alert":
            continue
        a = row.get("alert", {})
        alerts.append({
            "sid": a.get("signature_id"), "signature": a.get("signature"),
            "severity": a.get("severity"), "src_ip": row.get("src_ip"),
            "dst_ip": row.get("dest_ip"), "dst_port": row.get("dest_port"),
        })
    return alerts


def ai_triage(zeek_flows: list[dict], suri_alerts: list[dict]) -> dict:
    prompt = (
        "/no_think You are an autonomous Tier-2 SOC Analyst. Correlate these Zeek flows and "
        "Suricata IDS alerts from our isolated lab. Return ONLY valid JSON with keys: "
        "verdict (CONFIRMED_C2_BEACON or BENIGN), severity (CRITICAL/HIGH/LOW), "
        "confidence (integer 0 to 100), mitre_attack, compromised_host, malicious_c2_ip "
        "(empty string if BENIGN), c2_port (0 if BENIGN), reason.\n"
        f"Zeek: {json.dumps(zeek_flows)}\nSuricata: {json.dumps(suri_alerts[:8])}"
    )
    body = json.dumps({
        "model": "qwen3:14b", "stream": False, "think": False, "format": "json",
        "options": {"temperature": 0.1},
        "messages": [
            {"role": "system", "content": "Return compact valid JSON only. No markdown."},
            {"role": "user", "content": prompt},
        ],
    }).encode()
    req = urllib.request.Request(
        COLAB_URL, data=body, headers={"Content-Type": "application/json"}
    )
    raw = json.loads(urllib.request.urlopen(req, timeout=90).read().decode())
    text = (raw.get("message", {}).get("content") or "").strip()
    m = re.search(r"\{[\s\S]*\}", text)
    return json.loads(m.group(0)) if m else {"verdict": "BENIGN", "confidence": 0}


def evaluate_policy_gates(
    zeek: list[dict], suri: list[dict], verdict: dict, candidate_ip: str
) -> tuple[bool, dict]:
    not_protected = bool(candidate_ip) and not _is_protected(candidate_ip)
    zeek_match = any(f["dst_ip"] == candidate_ip and f["beacon_candidate"] for f in zeek)
    suri_hits = sum(1 for a in suri if a.get("dst_ip") == candidate_ip)
    dual_sensor = zeek_match and (suri_hits >= MIN_SURICATA_ALERTS)
    conf = int(verdict.get("confidence", 0) or 0)
    sev = str(verdict.get("severity", "")).upper()
    ai_ok = (
        verdict.get("verdict") == "CONFIRMED_C2_BEACON"
        and sev in ("CRITICAL", "HIGH")
        and conf >= MIN_AI_CONFIDENCE
    )
    if not candidate_ip:
        g1 = "SKIPPED (no_ioc_proposed)"
    elif _is_protected(candidate_ip):
        g1 = f"BLOCKED_PROTECTED_ASSET ({candidate_ip})"
    else:
        g1 = f"PASS ({candidate_ip} not protected)"
    gates = {
        "gate_1_protected_allowlist": g1,
        "gate_2_dual_sensor_corroboration": (
            f"PASS (zeek_beacon={zeek_match}, suri_alerts={suri_hits})"
            if dual_sensor else f"FAIL (zeek_beacon={zeek_match}, suri_alerts={suri_hits})"
        ),
        "gate_3_ai_confidence_threshold": (
            f"PASS (verdict={verdict.get('verdict')}, sev={sev}, conf={conf}>={MIN_AI_CONFIDENCE})"
            if ai_ok else f"FAIL (verdict={verdict.get('verdict')}, sev={sev}, conf={conf})"
        ),
    }
    return (not_protected and dual_sensor and ai_ok), gates


def _pa_api(params: dict[str, str]) -> ET.Element:
    _load_env()
    host = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
    params["key"] = os.environ.get("PANOS_API_KEY", "")
    ctx = ssl._create_unverified_context()
    data = urllib.parse.urlencode(params).encode()
    raw = urllib.request.urlopen(
        urllib.request.Request(f"https://{host}/api/", data=data), context=ctx, timeout=30
    ).read().decode()
    return ET.fromstring(raw)


def _pa_commit() -> str:
    res = _pa_api({"type": "commit", "cmd": "<commit></commit>"})
    job = res.findtext(".//job")
    if not job:
        return "NO_CHANGES"
    for _ in range(120):
        st = _pa_api({"type": "op", "cmd": f"<show><jobs><id>{job}</id></jobs></show>"})
        if (st.findtext(".//job/status") or "") == "FIN":
            return st.findtext(".//job/result") or "OK"
        time.sleep(2)
    return "TIMEOUT"


def _audit(action: str, detail: dict) -> None:
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "action": action, **detail}
    with AUDIT.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def enforce_panos_block(ioc: str) -> dict:
    obj_name = "ioc-auto-c2-" + ioc.replace(".", "-")
    vsys = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"
    print(f"  [PAN-OS 1/4] Creating unlicensed address object {obj_name} ({ioc}/32)...")
    _pa_api({
        "type": "config", "action": "set",
        "xpath": f"{vsys}/address/entry[@name='{obj_name}']",
        "element": f"<ip-netmask>{ioc}/32</ip-netmask><description>Auto-Remediated AI SOC C2 IOC</description>",
    })
    print(f"  [PAN-OS 2/4] Updating static group {GROUP_NAME} with {obj_name}...")
    _pa_api({
        "type": "config", "action": "set",
        "xpath": f"{vsys}/address-group/entry[@name='{GROUP_NAME}']",
        "element": f"<static><member>{obj_name}</member></static>",
    })
    print(f"  [PAN-OS 3/4] Pushing TOP deny rule {RULE_NAME} on fw-edge-01...")
    rule_xml = (
        "<from><member>app-fabric</member></from><to><member>untrust</member></to>"
        "<source><member>any</member></source><destination><member>" + GROUP_NAME + "</member></destination>"
        "<source-user><member>any</member></source-user><category><member>any</member></category>"
        "<application><member>any</member></application><service><member>any</member></service>"
        "<action>deny</action><log-end>yes</log-end>"
        "<description>Zero-touch auto-remediation by Zeek+Suricata+AI SOC</description>"
    )
    rule_xp = f"{vsys}/rulebase/security/rules/entry[@name='{RULE_NAME}']"
    _pa_api({"type": "config", "action": "set", "xpath": rule_xp, "element": rule_xml})
    _pa_api({"type": "config", "action": "move", "xpath": rule_xp, "where": "top"})
    print("  [PAN-OS 4/4] Committing candidate configuration live on fw-edge-01...")
    commit_res = _pa_commit()
    return {"object": obj_name, "group": GROUP_NAME, "rule": f"{RULE_NAME} (TOP)", "commit": commit_res}


def cmd_autoremediate(zeek_dir: Path, eve_path: Path, test_protected_ip: str = "") -> None:
    t0 = time.monotonic()
    zeek = parse_zeek(zeek_dir)
    suri = parse_suricata(eve_path)
    print(f"[1/4] Correlated {len(zeek)} Zeek flows & {len(suri)} Suricata IDS alerts.")
    print("[2/4] Sending correlated telemetry to Colab Tesla T4 GPU qwen3:14b...")
    verdict = ai_triage(zeek, suri)
    ioc = test_protected_ip or str(verdict.get("malicious_c2_ip") or "").strip()
    print(f"[3/4] Evaluating 3 deterministic auto-remediation safety gates for target '{ioc or 'NONE'}'...")
    passed, gates = evaluate_policy_gates(zeek, suri, verdict, ioc)
    if not passed:
        receipt = {
            "status": "AUTO_REMEDIATION_SKIPPED",
            "candidate_ip": ioc or None,
            "firewall_touched": False,
            "ai_verdict": verdict,
            "policy_gates": gates,
            "elapsed_sec": round(time.monotonic() - t0, 2),
        }
        _audit("AUTO_REMEDIATION_SKIPPED_GUARDRAIL", {"ioc": ioc or "NONE", "gates": gates})
        print("[4/4] GUARDRAIL STOPPED WRITE (zero firewall changes pushed):")
        print(json.dumps(receipt, indent=2))
        return

    print("[4/4] ALL 3 POLICY GATES PASSED -> EXECUTING AUTOMATIC PAN-OS REMEDIATION NOW!")
    panos_res = enforce_panos_block(ioc)
    mttr = round(time.monotonic() - t0, 2)
    receipt = {
        "status": "AUTO_REMEDIATION_COMMITTED",
        "ioc": ioc,
        "firewall_touched": True,
        "mttr_sec": mttr,
        "ai_verdict": verdict,
        "policy_gates": gates,
        "panos_enforcement": panos_res,
    }
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    _audit("AUTO_REMEDIATION_COMMITTED", {"ioc": ioc, "rule": RULE_NAME, "mttr_sec": mttr, "commit": panos_res["commit"]})
    print(json.dumps(receipt, indent=2))


def cmd_rollback(ioc: str) -> None:
    obj_name = "ioc-auto-c2-" + ioc.replace(".", "-")
    vsys = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"
    for xp in (
        f"{vsys}/rulebase/security/rules/entry[@name='{RULE_NAME}']",
        f"{vsys}/address-group/entry[@name='{GROUP_NAME}']",
        f"{vsys}/address/entry[@name='{obj_name}']",
    ):
        _pa_api({"type": "config", "action": "delete", "xpath": xp})
    commit_res = _pa_commit()
    _audit("AUTO_REMEDIATION_ROLLED_BACK", {"ioc": ioc, "commit": commit_res})
    print(json.dumps({"status": "ROLLED_BACK", "ioc": ioc, "commit": commit_res}, indent=2))


def cmd_panos_logs() -> None:
    q = f"(rule eq '{RULE_NAME}')"
    r1 = _pa_api({"type": "log", "log-type": "traffic", "nlogs": "10", "query": q})
    job = r1.findtext(".//job")
    rows = []
    if job:
        for _ in range(15):
            r2 = _pa_api({"type": "log", "action": "get", "job-id": job})
            if (r2.findtext(".//job/status") or "") == "FIN":
                for e in r2.findall(".//logs/entry")[:5]:
                    rows.append({
                        "time": e.findtext("receive_time"), "rule": e.findtext("rule"),
                        "src": e.findtext("src"), "dst": e.findtext("dst"),
                        "dport": e.findtext("dport"), "action": e.findtext("action"),
                    })
                break
            time.sleep(1)
    print(json.dumps({"panos_traffic_deny_hits": len(rows), "entries": rows}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description="Autonomous Zeek + Suricata + AI SOC PA-VM Remediation Agent")
    ap.add_argument("--auto-remediate", action="store_true", help="Run zero-touch triage, 3-gate check, and PA-VM block")
    ap.add_argument("--zeek-dir", type=Path, default=ZEEK_DIR, help="Zeek JSON log directory")
    ap.add_argument("--suri-eve", type=Path, default=SURI_EVE, help="Suricata eve.json path")
    ap.add_argument("--test-protected-ip", type=str, default="", help="Simulate protected-IP proposal to test Gate 1")
    ap.add_argument("--panos-logs", action="store_true", help="Query live PA-VM traffic deny logs")
    ap.add_argument("--rollback", type=str, default="", help="Safely remove auto-blocked IOC from PA-VM")
    args = ap.parse_args()
    if args.auto_remediate:
        cmd_autoremediate(args.zeek_dir, args.suri_eve, args.test_protected_ip)
    elif args.panos_logs:
        cmd_panos_logs()
    elif args.rollback:
        cmd_rollback(args.rollback)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
