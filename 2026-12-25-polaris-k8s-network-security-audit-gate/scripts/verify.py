#!/usr/bin/env python3
"""End-to-end 6-check verification of Fairwinds Polaris v10.2.9 Air-Gapped Audit Gate."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-polaris-k8s-network-security-audit-gate"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

SAFE_DEPLOY = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: hardened-netmon
  namespace: prod
spec:
  replicas: 2
  selector:
    matchLabels:
      app: hardened-netmon
  template:
    metadata:
      labels:
        app: hardened-netmon
    spec:
      automountServiceAccountToken: false
      hostNetwork: false
      hostPID: false
      hostIPC: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
      containers:
      - name: netmon
        image: alpine:3.20
        securityContext:
          privileged: false
          allowPrivilegeEscalation: false
          readOnlyRootFilesystem: true
          runAsNonRoot: true
          runAsUser: 1000
          capabilities:
            drop: ["ALL"]
"""

PRIV_HOSTNET_DEPLOY = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: bad-priv-hostnet
spec:
  selector:
    matchLabels:
      app: bad1
  template:
    metadata:
      labels:
        app: bad1
    spec:
      hostNetwork: true
      containers:
      - name: web
        image: nginx:1.27
        securityContext:
          privileged: true
          allowPrivilegeEscalation: true
"""

HOSTPID_ROOT_DEPLOY = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: bad-hostpid-root
spec:
  selector:
    matchLabels:
      app: bad2
  template:
    metadata:
      labels:
        app: bad2
    spec:
      hostPID: true
      hostIPC: true
      containers:
      - name: agent
        image: alpine:3.20
        securityContext:
          runAsUser: 0
          capabilities:
            add: ["SYS_ADMIN"]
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

    dexec(nodes["Prod-K8s-Cluster"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/polaris-gate.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/polaris-gate.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    bypass = dexec(nodes["Platform-Deployer"], "curl -sS --max-time 2 -X POST http://198.51.100.20:8080/v1/apply -d '{\"name\":\"bypass.yaml\"}'", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_BLOCKS_DIRECT_CLUSTER_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    c2, b2 = submit_yaml(nodes["Platform-Deployer"], "http://172.16.103.10:8080/v1/submit", "hardened-netmon.yaml", SAFE_DEPLOY)
    ok2 = (c2 == 200 and b2["decision"] == "APPROVED")
    record("T2_HARDENED_DEPLOYMENT_APPROVED_200", ok2, f"http={c2}, decision={b2['decision']}, name={b2.get('name')}")

    c3, b3 = submit_yaml(nodes["Platform-Deployer"], "http://172.16.103.10:8080/v1/submit", "bad-priv-hostnet.yaml", PRIV_HOSTNET_DEPLOY)
    (CAP / "polaris-blocked-priv-hostnet.json").write_text(json.dumps(b3, indent=2) + "\n")
    ok3 = (c3 == 403 and b3.get("reason") == "POLARIS_DANGER_VIOLATION"
           and "hostNetworkSet" in b3.get("danger_ids", [])
           and "privilegeEscalationAllowed" in b3.get("danger_ids", []))
    record("T3_POLARIS_BLOCKS_HOSTNETWORK_AND_PRIVILEGED_403", ok3, f"http={c3}, danger_ids={b3.get('danger_ids')}")

    c4, b4 = submit_yaml(nodes["Platform-Deployer"], "http://172.16.103.10:8080/v1/submit", "bad-hostpid-root.yaml", HOSTPID_ROOT_DEPLOY)
    (CAP / "polaris-blocked-hostpid-root.json").write_text(json.dumps(b4, indent=2) + "\n")
    ok4 = (c4 == 403 and b4.get("reason") == "POLARIS_DANGER_VIOLATION"
           and "hostPIDSet" in b4.get("danger_ids", [])
           and "hostIPCSet" in b4.get("danger_ids", []))
    record("T4_POLARIS_BLOCKS_HOSTPID_HOSTIPC_SYSADMIN_403", ok4, f"http={c4}, danger_ids={b4.get('danger_ids')}")

    stats = json.loads(dexec(nodes["Polaris-Audit-Gate"], "curl -sS http://127.0.0.1:8080/v1/stats").stdout)
    applied = json.loads(dexec(nodes["Prod-K8s-Cluster"], "curl -sS http://127.0.0.1:8080/v1/applied").stdout)
    bad_hits = sum(1 for m in applied["manifests"] if "bad-priv-hostnet" in m.get("manifest", "") or "bad-hostpid-root" in m.get("manifest", ""))
    ok5 = (stats["approved"] == 1 and stats["blocked"] == 2 and stats["danger_checks_total"] >= 5 and applied["count"] == 1 and bad_hits == 0)
    record("T5_STATS_AND_CLUSTER_ZERO_DANGEROUS_WORKLOADS", ok5, f"stats={stats}, applied_count={applied['count']}, bad_hits={bad_hits}")

    time.sleep(1.0)
    dexec(nodes["Prod-K8s-Cluster"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "polaris-gate.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-K8s-Cluster']}:/tmp/polaris-gate.pcap", str(pcap_dst)], check=True)
    raw_bytes = pcap_dst.read_bytes()
    wire_bad = (b"bad-priv-hostnet" in raw_bytes or b"bad-hostpid-root" in raw_bytes)
    td = dexec(nodes["Prod-K8s-Cluster"], "tcpdump -nn -r /tmp/polaris-gate.pcap 2>/dev/null").stdout
    gate_pkts = sum(1 for l in td.splitlines() if "172.16.103.10" in l)
    dev_pkts = sum(1 for l in td.splitlines() if "10.103.10.10" in l)
    ok6 = (len(raw_bytes) > 500 and gate_pkts >= 6 and dev_pkts == 0 and not wire_bad)
    record("T6_WIRE_PCAP_HARDENED_MANIFESTS_ONLY", ok6, f"pcap_bytes={len(raw_bytes)}, gate_pkts={gate_pkts}, dev_wire_pkts={dev_pkts}, wire_bad={wire_bad}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
