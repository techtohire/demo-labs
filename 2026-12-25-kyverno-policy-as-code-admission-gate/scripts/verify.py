#!/usr/bin/env python3
"""End-to-end 6-check verification of Kyverno CLI v1.20.0 Policy-as-Code Admission Gate."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-kyverno-policy-as-code-admission-gate"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

SAFE_POD = """apiVersion: v1
kind: Pod
metadata:
  name: compliant-net-app
spec:
  hostNetwork: false
  containers:
  - name: app
    image: alpine:3.20
    securityContext:
      privileged: false
"""
PRIV_LATEST_POD = """apiVersion: v1
kind: Pod
metadata:
  name: bad-priv-latest
spec:
  hostNetwork: false
  containers:
  - name: app
    image: nginx:latest
    securityContext:
      privileged: true
"""
HOSTNET_POD = """apiVersion: v1
kind: Pod
metadata:
  name: bad-hostnet
spec:
  hostNetwork: true
  containers:
  - name: app
    image: alpine:3.20
    securityContext:
      privileged: false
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

    # Start packet-buffered WAN wire capture on Prod-Cluster-API eth0
    dexec(nodes["Prod-Cluster-API"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/kyverno-gate.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/kyverno-gate.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: Edge-FRR-FW blocks direct bypass from GitOps-Client to Prod-Cluster-API
    bypass = dexec(nodes["GitOps-Client"], "curl -sS --max-time 2 -X POST http://198.51.100.20:8080/v1/apply -d '{\"name\":\"bypass\"}'", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_BLOCKS_DIRECT_CLUSTER_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: Compliant Pod approved (HTTP 200)
    c2, b2 = submit_yaml(nodes["GitOps-Client"], "http://172.16.101.10:8080/v1/submit", "compliant-pod.yaml", SAFE_POD)
    ok2 = (c2 == 200 and b2["decision"] == "APPROVED")
    record("T2_COMPLIANT_POD_APPROVED_200", ok2, f"http={c2}, decision={b2['decision']}, name={b2.get('name')}")

    # T3: Privileged + :latest Pod blocked 403 by Kyverno ClusterPolicy
    c3, b3 = submit_yaml(nodes["GitOps-Client"], "http://172.16.101.10:8080/v1/submit", "priv-latest.yaml", PRIV_LATEST_POD)
    (CAP / "kyverno-blocked-priv-latest.json").write_text(json.dumps(b3, indent=2) + "\n")
    ok3 = (c3 == 403 and b3.get("reason") == "KYVERNO_POLICY_DENIED" and "deny-privileged-containers" in b3.get("failed_rules", []) and "require-pinned-image-tag" in b3.get("failed_rules", []))
    record("T3_KYVERNO_BLOCKS_PRIV_AND_LATEST_403", ok3, f"http={c3}, failed_rules={b3.get('failed_rules')}")

    # T4: hostNetwork Pod blocked 403 by Kyverno ClusterPolicy
    c4, b4 = submit_yaml(nodes["GitOps-Client"], "http://172.16.101.10:8080/v1/submit", "hostnet.yaml", HOSTNET_POD)
    (CAP / "kyverno-blocked-hostnet.json").write_text(json.dumps(b4, indent=2) + "\n")
    ok4 = (c4 == 403 and b4.get("reason") == "KYVERNO_POLICY_DENIED" and "deny-host-network" in b4.get("failed_rules", []))
    record("T4_KYVERNO_BLOCKS_HOSTNETWORK_403", ok4, f"http={c4}, failed_rules={b4.get('failed_rules')}")

    # T5: Audit stats & Prod-Cluster-API ledger prove ONLY 1 compliant Pod applied & 0 policy violations
    stats = json.loads(dexec(nodes["GitOps-Client"], "curl -fsS http://172.16.101.10:8080/v1/stats").stdout)
    applied = json.loads(dexec(nodes["Prod-Cluster-API"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/v1/applied').read().decode())\"").stdout)
    (CAP / "kyverno-stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (CAP / "prod-cluster-applied.json").write_text(json.dumps(applied, indent=2) + "\n")
    blob = json.dumps(applied)
    bad_hits = sum(1 for tok in ("privileged: true", "hostNetwork: true", "nginx:latest") if tok in blob)
    ok5 = (stats["approved"] == 1 and stats["blocked"] == 2 and applied["count"] == 1 and bad_hits == 0)
    record("T5_STATS_AND_CLUSTER_ZERO_VIOLATIONS", ok5, f"stats={stats}, applied_count={applied['count']}, bad_hits={bad_hits}")

    # T6: Export WAN wire PCAP & verify 0 direct client packets and 0 forbidden payloads on wire
    time.sleep(1.0)
    dexec(nodes["Prod-Cluster-API"], "killall -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "kyverno-gate.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-Cluster-API']}:/tmp/kyverno-gate.pcap", str(pcap_local)], check=True)
    raw_pcap = pcap_local.read_bytes()
    dump = dexec(nodes["Prod-Cluster-API"], "tcpdump -nn -r /tmp/kyverno-gate.pcap 2>/dev/null").stdout
    gate_pkts = sum(1 for ln in dump.splitlines() if "172.16.101.10" in ln)
    cli_pkts = sum(1 for ln in dump.splitlines() if "10.101.10." in ln)
    wire_bad = sum(1 for tok in (b"privileged: true", b"hostNetwork: true", b"nginx:latest") if tok in raw_pcap)
    ok6 = (len(raw_pcap) > 500 and gate_pkts >= 10 and cli_pkts == 0 and wire_bad == 0)
    record("T6_WIRE_PCAP_COMPLIANT_ONLY_ZERO_FORBIDDEN", ok6, f"pcap_bytes={len(raw_pcap)}, gate_pkts={gate_pkts}, client_wire_pkts={cli_pkts}, wire_bad_hits={wire_bad}")

    passed = sum(1 for _, ok, _ in results if ok)
    lines = [
        "=== Kyverno CLI v1.20.0 Forced Policy-as-Code Admission Gate Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
