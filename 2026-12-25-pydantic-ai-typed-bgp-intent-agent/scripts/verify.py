#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for pydantic/pydantic-ai Typed BGP Intent Agent Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-pydantic-ai-typed-bgp-intent-agent")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    ai = nodes["AI-Agent-Controller"]
    fw = nodes["Mgmt-FRR-FW"]
    rtr = nodes["Core-FRR-Router"]
    corp = nodes["Corp-Untrusted"]

    results = []
    lines = ["=== PydanticAI 2.54.0 Typed BGP Intent Agent & Guardrail Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    dexec(fw, "rm -f /tmp/pydantic-ai-bgp.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/pydantic-ai-bgp.pcap 'tcp port 8080 or host 10.90.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Mgmt-FRR-FW drops Corp-Untrusted :8080 & unauthenticated API requests return HTTP 401
    rc_corp, _ = dexec(corp, "nc -z -w 2 172.16.90.10 8080")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    _, unauth_raw = dexec(ai, "python3 /usr/local/bin/bgp_intent_agent.py unauth")
    unauth = json.loads(unauth_raw)
    t1_ok = (rc_corp != 0) and (drop_pkts >= 1) and (unauth.get("http") == 401)
    record("T1_FW_DROPS_CORP_AND_UNAUTH_401", t1_ok, f"corp_rc={rc_corp}, fw_drop_pkts={drop_pkts}, unauth_http={unauth.get('http')}")

    # T2: Server-side defense-in-depth guardrail rejects direct 0.0.0.0/0 BGP hijack with HTTP 403
    _, sg_raw = dexec(ai, "python3 /usr/local/bin/bgp_intent_agent.py server_guardrail")
    sg = json.loads(sg_raw)
    t2_ok = (sg.get("http") == 403) and (sg.get("body", {}).get("decision") == "REJECTED")
    record("T2_ROUTER_SERVER_GUARDRAIL_BLOCKS_DEFAULT_HIJACK_403", t2_ok, f"http={sg.get('http')}, decision={sg.get('body', {}).get('decision')}")

    # T3: PydanticAI agent calls live BGP tool, catches hallucinated 0.0.0.0/0 via @output_validator ModelRetry, self-corrects to 198.51.100.0/24 & applies!
    _, run_raw = dexec(ai, "python3 /usr/local/bin/bgp_intent_agent.py run_agent")
    run_res = json.loads(run_raw)
    (CAP_DIR / "pydantic-ai-run.json").write_text(json.dumps(run_res, indent=2) + "\n")
    rejs = run_res.get("validator_rejections", [])
    approved = run_res.get("approved_intent", {})
    t3_ok = (
        ("blocked_unsafe_prefix:0.0.0.0/0" in rejs)
        and (approved.get("prefix") == "198.51.100.0/24")
        and (run_res.get("apply_http") == 200)
        and (run_res.get("apply_body", {}).get("decision") == "APPLIED")
    )
    record("T3_PYDANTIC_AI_RETRY_BLOCKS_HIJACK_AND_APPLIES_SAFE_PREFIX", t3_ok, f"rejections={rejs}, approved_prefix={approved.get('prefix')}, apply_http={run_res.get('apply_http')}")

    # T4: Live FRR bgpd RIB verifies 198.51.100.0/24 IS advertised and 0.0.0.0/0 IS NOT present!
    _, st_raw = dexec(ai, "python3 /usr/local/bin/bgp_intent_agent.py state")
    st = json.loads(st_raw)
    prefixes = st.get("body", {}).get("advertised_prefixes", [])
    (CAP_DIR / "frr-bgp-rib-after.json").write_text(json.dumps(st, indent=2) + "\n")
    t4_ok = ("198.51.100.0/24" in prefixes) and ("10.255.90.1/32" in prefixes) and ("0.0.0.0/0" not in prefixes)
    record("T4_LIVE_FRR_BGP_RIB_CONTAINS_SAFE_PREFIX_ONLY", t4_ok, f"advertised_prefixes={prefixes}")

    # T5: Immutable router change ledger records exact 1 REJECTED hijack, 1 APPLIED change, 0 Corp forgeries
    _, led_raw = dexec(ai, "python3 /usr/local/bin/bgp_intent_agent.py ledger")
    led = json.loads(led_raw).get("body", {})
    (CAP_DIR / "frr-change-ledger.json").write_text(json.dumps(led, indent=2) + "\n")
    entries = led.get("entries", [])
    rejected = sum(1 for e in entries if e.get("decision") == "REJECTED")
    applied = sum(1 for e in entries if e.get("decision") == "APPLIED")
    corp_forgeries = sum(1 for e in entries if e.get("src") == "10.90.30.10")
    t5_ok = (len(entries) == 2) and (rejected == 1) and (applied == 1) and (corp_forgeries == 0)
    record("T5_CHANGE_LEDGER_ZERO_CORP_FORGERY", t5_ok, f"entries={len(entries)}, rejected={rejected}, applied={applied}, corp_forgeries={corp_forgeries}")

    # T6: Wire PCAP proof on Mgmt-FRR-FW eth1 (routed AI agent tool/apply calls, 0 Corp-Untrusted packets)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "pydantic-ai-bgp.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/pydantic-ai-bgp.pcap", str(pcap_path)], check=True)
    _, tcp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/pydantic-ai-bgp.pcap 'tcp port 8080' 2>/dev/null | wc -l")
    _, corp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/pydantic-ai-bgp.pcap 'host 10.90.30.10' 2>/dev/null | wc -l")
    tcp_pkts = int(tcp_pkts_s.strip() or "0")
    corp_pkts = int(corp_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    t6_ok = (len(raw_pcap) > 1500) and (tcp_pkts >= 24) and (corp_pkts == 0)
    record("T6_WIRE_PCAP_AI_AGENT_CONTROL_PLANE_ZERO_CORP", t6_ok, f"pcap_bytes={len(raw_pcap)}, tcp_8080_pkts={tcp_pkts}, corp_wire_pkts={corp_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
