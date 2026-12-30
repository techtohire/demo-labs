#!/usr/bin/env python3
"""End-to-end 6-check verification of ControlPlane Kubesec v2.15.0 Risk-Scoring Gate."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-kubesec-risk-scoring-admission-gate"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

HARDENED_POD = """apiVersion: v1
kind: Pod
metadata:
  name: hardened-vault-proxy
  namespace: prod
spec:
  serviceAccountName: vault-sa
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 10001
    seccompProfile:
      type: RuntimeDefault
  containers:
  - name: proxy
    image: alpine:3.20
    securityContext:
      privileged: false
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      runAsNonRoot: true
      runAsUser: 10001
      capabilities:
        drop: ["ALL"]
"""

CRIT_PRIV_POD = """apiVersion: v1
kind: Pod
metadata:
  name: bad-priv-sysadmin
spec:
  hostNetwork: true
  hostPID: true
  containers:
  - name: app
    image: alpine:3.20
    securityContext:
      privileged: true
      capabilities:
        add: ["SYS_ADMIN"]
"""

LOW_SCORE_POD = """apiVersion: v1
kind: Pod
metadata:
  name: bare-default-pod
spec:
  containers:
  - name: web
    image: nginx:1.27
"""

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def submit_yaml(cid, url, name, manifest):
    py = (
        "import json, urllib.request, urllib.error\n"
        f"req = urllib.request.Request({url!r}, data=json.dumps({{'name': {name!r}, 'manifest': {manifest!r}}}).encode(), headers={{'Content-Type': 'application/json'}})\n"
        "try:\n"
        "    r = urllib.request.urlopen(req, timeout=25)\n"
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

    dexec(nodes["Prod-K8s-API"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/kubesec-gate.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/kubesec-gate.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    bypass = dexec(nodes["DevSecOps-Client"], "curl -sS --max-time 2 -X POST http://198.51.100.20:8080/v1/apply -d '{\"name\":\"bypass.yaml\"}'", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_BLOCKS_DIRECT_API_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    c2, b2 = submit_yaml(nodes["DevSecOps-Client"], "http://172.16.111.10:8080/v1/submit", "hardened-vault-proxy.yaml", HARDENED_POD)
    ok2 = (c2 == 200 and b2["decision"] == "APPROVED" and b2.get("score", 0) >= 5)
    record("T2_HIGH_SCORE_HARDENED_POD_APPROVED_200", ok2, f"http={c2}, score={b2.get('score')}, passed_cnt={len(b2.get('passed', []))}")

    c3, b3 = submit_yaml(nodes["DevSecOps-Client"], "http://172.16.111.10:8080/v1/submit", "bad-priv-sysadmin.yaml", CRIT_PRIV_POD)
    (CAP / "kubesec-blocked-critical.json").write_text(json.dumps(b3, indent=2) + "\n")
    ok3 = (c3 == 403 and b3.get("reason") == "KUBESEC_RISK_SCORE_REJECTED" and b3.get("score", 0) < 0 and len(b3.get("critical_ids", [])) >= 2)
    record("T3_KUBESEC_BLOCKS_NEGATIVE_SCORE_CRITICAL_POD_403", ok3, f"http={c3}, score={b3.get('score')}, critical_ids={b3.get('critical_ids')}")

    c4, b4 = submit_yaml(nodes["DevSecOps-Client"], "http://172.16.111.10:8080/v1/submit", "bare-default-pod.yaml", LOW_SCORE_POD)
    (CAP / "kubesec-blocked-lowscore.json").write_text(json.dumps(b4, indent=2) + "\n")
    ok4 = (c4 == 403 and b4.get("reason") == "KUBESEC_RISK_SCORE_REJECTED" and b4.get("score", 99) < 5)
    record("T4_KUBESEC_BLOCKS_UNDERHARDENED_LOW_SCORE_403", ok4, f"http={c4}, score={b4.get('score')}, min_required=5")

    stats = json.loads(dexec(nodes["Kubesec-Risk-Gate"], "curl -sS http://127.0.0.1:8080/v1/stats").stdout)
    applied = json.loads(dexec(nodes["Prod-K8s-API"], "curl -sS http://127.0.0.1:8080/v1/applied").stdout)
    bad_hits = sum(1 for m in applied["manifests"] if "bad-priv-sysadmin" in m.get("manifest", "") or "bare-default-pod" in m.get("manifest", ""))
    ok5 = (stats["approved"] == 1 and stats["blocked"] == 2 and stats["critical_findings_total"] >= 2 and applied["count"] == 1 and bad_hits == 0)
    record("T5_STATS_AND_API_LEDGER_HIGH_SCORE_ONLY", ok5, f"stats={stats}, applied_count={applied['count']}, bad_hits={bad_hits}")

    time.sleep(1.0)
    dexec(nodes["Prod-K8s-API"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "kubesec-gate.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-K8s-API']}:/tmp/kubesec-gate.pcap", str(pcap_dst)], check=True)
    raw = pcap_dst.read_bytes()
    wire_bad = (b"bad-priv-sysadmin" in raw or b"bare-default-pod" in raw)
    td = dexec(nodes["Prod-K8s-API"], "tcpdump -nn -r /tmp/kubesec-gate.pcap 2>/dev/null").stdout
    gate_pkts = sum(1 for l in td.splitlines() if "172.16.111.10" in l)
    dev_pkts = sum(1 for l in td.splitlines() if "10.111.10.10" in l)
    ok6 = (len(raw) > 500 and gate_pkts >= 6 and dev_pkts == 0 and not wire_bad)
    record("T6_WIRE_PCAP_HARDENED_HIGH_SCORE_ONLY", ok6, f"pcap_bytes={len(raw)}, gate_pkts={gate_pkts}, dev_wire_pkts={dev_pkts}, wire_bad={wire_bad}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
