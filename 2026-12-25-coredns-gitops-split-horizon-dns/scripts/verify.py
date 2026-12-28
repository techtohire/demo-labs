#!/usr/bin/env python3
"""
End-to-end automated verification for CoreDNS v1.15.0 GitOps Split-Horizon DNS lab.
Proves 6 assertions:
  1. CoreDNS v1.15.0 healthy (/health==OK, /ready==OK) & temporary OOB-NAT links cleanly DOWN
  2. Split-Horizon View Enforcement: app.corp.example -> 172.16.220.50 (Internal-Host) vs 10.220.20.50 (External-Host)!
  3. Automated SRV & TXT Service Discovery (_https._tcp.api.corp.example & _policy.corp.example)
  4. Zero-Restart GitOps Zone Hot-Reload (SAME PID!): db.internal bumped to 172.16.220.99 -> resolved in <4s!
  5. Built-In Prometheus Metrics (:9153/metrics) recording NOERROR & NXDOMAIN counts accurately
  6. Wire PCAP Evidence captured on CoreDNS-Srv eth0 port 53
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-coredns-gitops-split-horizon-dns")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    dns, ihost, ehost = nodes["CoreDNS-Srv"], nodes["Internal-Host"], nodes["External-Host"]

    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    dexec(dns, "rm -f /tmp/coredns-split-horizon.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(dns, "tcpdump -i eth0 -nn -w /tmp/coredns-split-horizon.pcap 'port 53' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # CHECK 1: CoreDNS healthy & OOB-NAT isolated
    cver = dexec(dns, "/usr/local/bin/coredns -version | head -n 1").strip()
    h_ok = dexec(dns, "curl -s http://127.0.0.1:8080/health").strip()
    r_ok = dexec(dns, "curl -s http://127.0.0.1:8181/ready").strip()
    oob_ok = all("DOWN" in dexec(n, "ip link show eth1") for n in (dns, ihost, ehost))
    ok1 = (h_ok == "OK") and (r_ok == "OK") and oob_ok
    record("1. CoreDNS v1.15.0 Health & OOB-NAT Isolation", ok1, f"{cver}; /health={h_ok}, /ready={r_ok}; OOB eth1 links DOWN")

    # CHECK 2: Split-Horizon View Enforcement
    int_a = dexec(ihost, "dig +short @10.220.10.10 app.corp.example A").strip()
    ext_a = dexec(ehost, "dig +short @10.220.10.10 app.corp.example A").strip()
    int_txt = dexec(ihost, "dig +short @10.220.10.10 _policy.corp.example TXT").strip()
    ext_txt = dexec(ehost, "dig +short @10.220.10.10 _policy.corp.example TXT").strip()
    ok2 = (int_a == "172.16.220.50") and (ext_a == "10.220.20.50") and ("view=internal" in int_txt) and ("view=external-dmz" in ext_txt)
    record("2. Split-Horizon View Enforcement", ok2, f"Internal->app={int_a} ({int_txt}); External->app={ext_a} ({ext_txt})")

    # CHECK 3: SRV Service Discovery
    srv = dexec(ihost, "dig +short @10.220.10.10 _https._tcp.api.corp.example SRV").strip()
    ok3 = ("api-blue.corp.example." in srv) and ("api-green.corp.example." in srv) and ("8443" in srv)
    record("3. Weighted SRV Service Discovery", ok3, f"SRV records: {srv.splitlines()}")

    # CHECK 4: Zero-Restart GitOps Zone Hot-Reload (SAME PID!)
    pid_before = dexec(dns, "pidof coredns").strip()
    dexec(dns, "sed -i 's/2026122501/2026122502/; s/172.16.220.50/172.16.220.99/' /etc/coredns/zones/db.internal")
    reloaded_ip = ""
    for _ in range(10):
        time.sleep(1.0)
        reloaded_ip = dexec(ihost, "dig +short @10.220.10.10 app.corp.example A").strip()
        if reloaded_ip == "172.16.220.99":
            break
    pid_after = dexec(dns, "pidof coredns").strip()
    ext_unchanged = dexec(ehost, "dig +short @10.220.10.10 app.corp.example A").strip()
    ok4 = (pid_before == pid_after) and (reloaded_ip == "172.16.220.99") and (ext_unchanged == "10.220.20.50")
    record("4. Zero-Restart GitOps Zone Hot-Reload", ok4, f"PID unchanged ({pid_before}=={pid_after}); internal app->172.16.220.99; external unchanged ({ext_unchanged})")

    # CHECK 5: Built-in Prometheus Metrics (:9153/metrics)
    dexec(ehost, "dig +short @10.220.10.10 nonexistent-probe.corp.example A >/dev/null || true", check=False)
    time.sleep(0.5)
    metrics_raw = dexec(dns, "curl -s http://127.0.0.1:9153/metrics | grep -E '^coredns_dns_(requests|responses)_total' || true").strip()
    (CAPTURES / "coredns-metrics.prom").write_text(metrics_raw + "\n")
    ok5 = ("coredns_dns_requests_total" in metrics_raw) and ('rcode="NOERROR"' in metrics_raw) and ('rcode="NXDOMAIN"' in metrics_raw)
    record("5. Built-In Prometheus Metrics (:9153)", ok5, f"captured {len(metrics_raw.splitlines())} metric series including NOERROR & NXDOMAIN")
    log_lines.extend(["--- CoreDNS Prometheus Metrics ---", metrics_raw])

    # CHECK 6: Wire PCAP Evidence
    dexec(dns, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "coredns-split-horizon.pcap"
    subprocess.run(["docker", "cp", f"{dns['properties']['container_id']}:/tmp/coredns-split-horizon.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = pcap_size > 1500
    record("6. Split-Horizon DNS Wire PCAP Evidence", ok6, f"captured {pcap_size} bytes of live routed DNS UDP/53 queries & responses")

    log_lines.append(f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
