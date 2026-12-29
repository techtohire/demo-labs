#!/usr/bin/env python3
"""End-to-end 6-check verification of PyCQA/bandit 1.9.4 AI-Code SAST Admission Gate."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-bandit-ai-code-sast-admission-gate"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

SAFE_SCRIPT = """import subprocess
def check_bgp():
    return subprocess.run(["vtysh", "-c", "show bgp summary"], capture_output=True, text=True)
"""
SHELL_INJ_SCRIPT = """import subprocess
def apply_cmd(user_cmd):
    return subprocess.Popen(user_cmd, shell=True)
"""
EVAL_YAML_SCRIPT = """import yaml
def load_policy(raw_text):
    obj = yaml.load(raw_text)
    return eval(str(obj))
"""

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def submit_code(cid, url, filename, code):
    py = (
        "import json, urllib.request, urllib.error\n"
        f"req = urllib.request.Request({url!r}, data=json.dumps({{'filename': {filename!r}, 'code': {code!r}}}).encode(), headers={{'Content-Type': 'application/json'}})\n"
        "try:\n"
        "    r = urllib.request.urlopen(req, timeout=10)\n"
        "    print(r.status)\n"
        "    print(r.read().decode())\n"
        "except urllib.error.HTTPError as e:\n"
        "    print(e.code)\n"
        "    print(e.read().decode())\n"
    )
    out = subprocess.run(["docker", "exec", cid, "python3", "-c", py], check=True, capture_output=True, text=True).stdout.strip().splitlines()
    return int(out[0]), json.loads("\n".join(out[1:]))

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Start packet-buffered WAN wire capture on Prod-Automation-Runner eth0
    dexec(nodes["Prod-Automation-Runner"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/bandit-sast-gate.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/bandit-sast-gate.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: Direct bypass from AI-Code-Agent to Prod-Automation-Runner blocked by Edge-FRR-FW
    bypass = dexec(nodes["AI-Code-Agent"], "curl -sS --max-time 2 -X POST http://198.51.100.20:8080/v1/deploy -d '{\"filename\":\"x.py\"}'", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_BLOCKS_DIRECT_AGENT_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: Clean Python NetOps script approved (HTTP 200)
    c2, b2 = submit_code(nodes["AI-Code-Agent"], "http://172.16.96.10:8080/v1/submit", "safe_bgp_check.py", SAFE_SCRIPT)
    ok2 = (c2 == 200 and b2["decision"] == "APPROVED")
    record("T2_CLEAN_NETOPS_SCRIPT_APPROVED_200", ok2, f"http={c2}, decision={b2['decision']}, filename={b2.get('filename')}")

    # T3: AI-generated shell=True command-injection script blocked 403 (Bandit B602)
    c3, b3 = submit_code(nodes["AI-Code-Agent"], "http://172.16.96.10:8080/v1/submit", "ai_shell_inj.py", SHELL_INJ_SCRIPT)
    (CAP / "bandit-blocked-b602.json").write_text(json.dumps(b3, indent=2) + "\n")
    ok3 = (c3 == 403 and b3.get("reason") == "SAST_POLICY_BLOCKED" and "B602" in b3.get("test_ids", []))
    record("T3_BANDIT_BLOCKS_SHELL_TRUE_B602_403", ok3, f"http={c3}, test_ids={b3.get('test_ids')}")

    # T4: AI-generated eval() + unsafe yaml.load() script blocked 403 (Bandit B307 + B506)
    c4, b4 = submit_code(nodes["AI-Code-Agent"], "http://172.16.96.10:8080/v1/submit", "ai_eval_yaml.py", EVAL_YAML_SCRIPT)
    (CAP / "bandit-blocked-b307-b506.json").write_text(json.dumps(b4, indent=2) + "\n")
    ok4 = (c4 == 403 and b4.get("reason") == "SAST_POLICY_BLOCKED" and "B307" in b4.get("test_ids", []) and "B506" in b4.get("test_ids", []))
    record("T4_BANDIT_BLOCKS_EVAL_AND_YAML_LOAD_403", ok4, f"http={c4}, test_ids={b4.get('test_ids')}")

    # T5: Audit stats & Prod-Automation-Runner ledger prove ONLY 1 safe script deployed & 0 vulnerable scripts
    stats = json.loads(dexec(nodes["AI-Code-Agent"], "curl -fsS http://172.16.96.10:8080/v1/stats").stdout)
    deployed = json.loads(dexec(nodes["Prod-Automation-Runner"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/v1/approved').read().decode())\"").stdout)
    (CAP / "bandit-gate-stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (CAP / "prod-approved-scripts.json").write_text(json.dumps(deployed, indent=2) + "\n")
    blob = json.dumps(deployed)
    vuln_hits = sum(1 for tok in ("shell=True", "yaml.load", "eval(") if tok in blob)
    ok5 = (stats["approved"] == 1 and stats["blocked"] == 2 and deployed["count"] == 1 and vuln_hits == 0)
    record("T5_STATS_AND_RUNNER_ZERO_VULNERABLE_CODE", ok5, f"stats={stats}, deployed_count={deployed['count']}, vuln_hits={vuln_hits}")

    # T6: Export WAN wire PCAP & verify 0 direct agent packets and 0 vulnerable payloads on wire
    dexec(nodes["Prod-Automation-Runner"], "killall -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "bandit-sast-gate.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-Automation-Runner']}:/tmp/bandit-sast-gate.pcap", str(pcap_local)], check=True)
    raw_pcap = pcap_local.read_bytes()
    dump = dexec(nodes["Prod-Automation-Runner"], "tcpdump -nn -r /tmp/bandit-sast-gate.pcap 2>/dev/null").stdout
    gate_pkts = sum(1 for ln in dump.splitlines() if "172.16.96.10" in ln)
    agent_pkts = sum(1 for ln in dump.splitlines() if "10.96.10." in ln)
    wire_vuln_hits = sum(1 for tok in (b"shell=True", b"yaml.load", b"eval(") if tok in raw_pcap)
    ok6 = (len(raw_pcap) > 500 and gate_pkts >= 10 and agent_pkts == 0 and wire_vuln_hits == 0)
    record("T6_WIRE_PCAP_SAFE_DEPLOY_ONLY_ZERO_VULN", ok6, f"pcap_bytes={len(raw_pcap)}, gate_pkts={gate_pkts}, agent_wire_pkts={agent_pkts}, wire_vuln_hits={wire_vuln_hits}")

    passed = sum(1 for _, ok, _ in results if ok)
    lines = [
        "=== PyCQA/bandit 1.9.4 AI-Code SAST Admission Gate Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
