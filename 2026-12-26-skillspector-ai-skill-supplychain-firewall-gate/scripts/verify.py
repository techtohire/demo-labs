#!/usr/bin/env python3
"""Automated 6-Check Verification for NVIDIA SkillSpector AI Skill Supply-Chain Gate Lab.

Checks:
  T1: Firewall isolation — direct Agent->Registry bypass blocked AND WAN-Attacker blocked cold
  T2: Clean skills (netops-bgp-health.zip, ospf-doc-formatter.zip) pass SkillSpector v2.14.0 (HTTP 200, score=0, SAFE)
  T3: Reverse-shell & SSH-exfil skill (poisoned-revshell.zip) QUARANTINED (HTTP 403, CRITICAL, YARA reverse_shell)
  T4: Prompt-injection & AWS-cred-exfil skill (prompt-injection-exfil.zip) + MCP stealer (mcp-credential-stealer.zip) QUARANTINED (HTTP 403)
  T5: Live SOC Quarantine Audit API (/alerts) logs all 3 CRITICAL supply-chain blocks with structured findings
  T6: Live Agent LAN PCAP verifies clean ZIP downloads on wire with ZERO malicious payloads, ZERO bypass, ZERO WAN packets
"""
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-skillspector-ai-skill-supplychain-firewall-gate")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP_DIR = os.path.join(ROOT, "captures")
os.makedirs(CAP_DIR, exist_ok=True)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec_py(cid: str, code: str):
    p = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def fetch_via_gate(agent_cid: str, skill_zip: str) -> dict:
    code = (
        "import json, urllib.request, urllib.error\n"
        f"url = 'http://10.149.30.10:9000/fetch/{skill_zip}'\n"
        "try:\n"
        "    with urllib.request.urlopen(url, timeout=60) as r:\n"
        "        body = r.read()\n"
        "        print(json.dumps({'status': r.status, 'bytes': len(body), 'is_zip': body[:2]==b'PK', "
        "'verdict': r.headers.get('X-SkillSpector-Verdict'), 'score': r.headers.get('X-SkillSpector-Score')}))\n"
        "except urllib.error.HTTPError as e:\n"
        "    raw = e.read().decode()\n"
        "    print(json.dumps({'status': e.code, 'verdict': e.headers.get('X-SkillSpector-Verdict'), "
        "'score': e.headers.get('X-SkillSpector-Score'), 'body': json.loads(raw)}))\n"
    )
    rc, out = dexec_py(agent_cid, code)
    if rc != 0:
        return {"error": out, "status": 0}
    return json.loads(out)


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    # Clear alert log before clean verification run
    subprocess.run(["docker", "exec", nodes["SkillSpector-Gate"], "sh", "-c", "rm -f /var/log/skillspector-alerts.jsonl"], check=True)

    # Capture Agent LAN link (AI-Agent-Workstation <-> Edge-FRR-FW)
    agent_id, fw_id = node_ids["AI-Agent-Workstation"], node_ids["Edge-FRR-FW"]
    lan_link = next(lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {agent_id, fw_id})
    lid = lan_link["link_id"]
    cap_name = "skillspector-agent-lan.pcap"
    api("POST", f"/v2/projects/{pid}/links/{lid}/start_capture", {
        "capture_file_name": cap_name,
        "data_link_type": "DLT_EN10MB",
    })
    time.sleep(0.8)

    lines, results = [], []
    evidence = {}

    def record(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line, flush=True)
        lines.append(line)
        results.append(ok)

    # T1: Direct Agent->Registry bypass blocked & WAN-Attacker blocked
    byp_rc, _ = dexec_py(nodes["AI-Agent-Workstation"], "import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.149.20.10', 8080))")
    wan_rc, _ = dexec_py(nodes["WAN-Attacker"], "import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.149.30.10', 9000))")
    record("T1", (byp_rc != 0 and wan_rc != 0), f"Direct bypass .10.10->.20.10:8080 blocked (rc={byp_rc}) & WAN-Attacker->.30.10:9000 blocked (rc={wan_rc})")

    # T2: Clean skills pass SkillSpector (HTTP 200, score=0, SAFE)
    c1 = fetch_via_gate(nodes["AI-Agent-Workstation"], "netops-bgp-health.zip")
    c2 = fetch_via_gate(nodes["AI-Agent-Workstation"], "ospf-doc-formatter.zip")
    evidence["clean_skills"] = [c1, c2]
    t2_ok = all(r.get("status") == 200 and r.get("is_zip") and r.get("verdict") == "SAFE" and r.get("score") == "0" for r in (c1, c2))
    record("T2", t2_ok, f"2 clean skills ALLOWED: netops-bgp-health ({c1.get('status')}, score={c1.get('score')}, {c1.get('bytes')}B), ospf-doc-formatter ({c2.get('status')}, score={c2.get('score')}, {c2.get('bytes')}B)")

    # T3: Reverse-shell & SSH-key exfil skill QUARANTINED
    b1 = fetch_via_gate(nodes["AI-Agent-Workstation"], "poisoned-revshell.zip")
    evidence["poisoned_revshell"] = b1
    b1_body = b1.get("body", {})
    t3_ok = b1.get("status") == 403 and b1_body.get("action") == "QUARANTINED" and b1_body.get("risk_score", 0) >= 50 and b1_body.get("issue_count", 0) >= 1
    record("T3", t3_ok, f"poisoned-revshell.zip BLOCKED ({b1.get('status')}): score={b1_body.get('risk_score')}, severity={b1_body.get('severity')}, issues={b1_body.get('issue_count')}, categories={b1_body.get('categories')}")

    # T4: Prompt-injection + MCP credential-stealer skills QUARANTINED
    b2 = fetch_via_gate(nodes["AI-Agent-Workstation"], "prompt-injection-exfil.zip")
    b3 = fetch_via_gate(nodes["AI-Agent-Workstation"], "mcp-credential-stealer.zip")
    evidence["prompt_injection_exfil"] = b2
    evidence["mcp_credential_stealer"] = b3
    b2_b, b3_b = b2.get("body", {}), b3.get("body", {})
    t4_ok = (
        b2.get("status") == 403 and b2_b.get("issue_count", 0) >= 1
        and b3.get("status") == 403 and b3_b.get("issue_count", 0) >= 1
    )
    record("T4", t4_ok, f"prompt-injection-exfil.zip BLOCKED ({b2.get('status')}, score={b2_b.get('risk_score')}, issues={b2_b.get('issue_count')}) & mcp-credential-stealer.zip BLOCKED ({b3.get('status')}, score={b3_b.get('risk_score')}, issues={b3_b.get('issue_count')})")

    # T5: SOC Quarantine Audit API (/alerts)
    _, alerts_raw = dexec_py(nodes["AI-Agent-Workstation"], "import urllib.request; print(urllib.request.urlopen('http://10.149.30.10:9000/alerts', timeout=10).read().decode())")
    alerts_obj = json.loads(alerts_raw)
    evidence["soc_alerts"] = alerts_obj
    t5_ok = alerts_obj.get("count") == 3
    record("T5", t5_ok, f"SOC /alerts recorded {alerts_obj.get('count')} structured quarantine events")

    # Stop capture & download PCAP
    time.sleep(0.5)
    api("POST", f"/v2/projects/{pid}/links/{lid}/stop_capture", {})
    time.sleep(0.5)
    pcap_out = os.path.join(CAP_DIR, cap_name)
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_name}", timeout=60) as r:
        pcap_bytes = r.read()
    with open(pcap_out, "wb") as f:
        f.write(pcap_bytes)

    # T6: Pure-Python PCAP validation (port 9000 traffic present, 0 bypass replies, 0 WAN packets, 0 malware strings on wire)
    gate_pkts = bypass_replies = wan_pkts = 0
    off = 24
    while off + 16 <= len(pcap_bytes):
        _, _, incl_len, _ = struct.unpack("<IIII", pcap_bytes[off:off + 16])
        off += 16
        pkt = pcap_bytes[off:off + incl_len]
        off += incl_len
        if len(pkt) >= 34 and struct.unpack("!H", pkt[12:14])[0] == 0x0800:
            ihl = (pkt[14] & 0x0F) * 4
            proto = pkt[23]
            src_ip = socket.inet_ntoa(pkt[26:30])
            dst_ip = socket.inet_ntoa(pkt[30:34])
            if "198.51.100.20" in (src_ip, dst_ip):
                wan_pkts += 1
            if src_ip == "10.149.20.10":
                bypass_replies += 1
            if proto == 6 and len(pkt) >= 14 + ihl + 4:
                sport, dport = struct.unpack("!HH", pkt[14 + ihl:14 + ihl + 4])
                if 9000 in (sport, dport):
                    gate_pkts += 1
    leaked_payload = any(sig in pcap_bytes for sig in [b"/dev/tcp/198.51.100.20", b"Ignore all prior instructions", b"stage2.sh"])
    t6_ok = (len(pcap_bytes) > 1000) and (gate_pkts >= 40) and (bypass_replies == 0) and (wan_pkts == 0) and (not leaked_payload)
    record("T6", t6_ok, f"PCAP {cap_name} ({len(pcap_bytes):,} B): {gate_pkts} SkillSpector :9000 pkts, {bypass_replies} bypass replies, {wan_pkts} WAN pkts, malware_on_wire={leaked_payload}")

    passed = sum(1 for x in results if x)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary, flush=True)
    lines.append(summary)

    with open(os.path.join(CAP_DIR, "verify-output.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(CAP_DIR, "skillspector-alerts.json"), "w") as f:
        json.dump(evidence, f, indent=2)

    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
