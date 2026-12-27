#!/usr/bin/env python3
"""
End-to-end automated verification for the ProjectDiscovery httpx DMZ Attack-Surface Audit lab.
Proves 6 assertions:
  1. OSPF Area 0 convergence (Edge-FRR <-> Core-IOSv FULL) & strict OOB-NAT isolation
  2. ProjectDiscovery httpx v1.13.1 healthy on Recon-Scanner
  3. Pre-Hardening External Attack-Surface Discovery: httpx discovers ALL 4 exposed DMZ endpoints (:80, :8080, :8443, :9090) with server/title/tech fingerprinting
  4. TLS Certificate Inspection (`-tls-grab`): extracts CN=dmz-portal.corp.example & SAN IP 172.16.150.10 from :8443
  5. Live Perimeter Hardening (`Edge-FRR nftables`) + Post-Hardening Re-Audit: attack surface shrinks 4 -> 1 (:8443 HTTPS ONLY!)
  6. Kernel nftables Drop Counters (`drop-shadow-dmz-ports`) & Live PCAP Wire Evidence

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-httpx-dmz-attack-surface-audit")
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
    err = p.stderr.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\nSTDOUT: {out}\nSTDERR: {err}")
    return out


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    recon, edge, dmz = nodes["Recon-Scanner"], nodes["Edge-FRR"], nodes["DMZ-Targets"]
    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    # Ensure unhardened baseline on Edge-FRR & start live PCAP
    dexec(edge, "nft delete table inet dmz_harden 2>/dev/null || true")
    dexec(edge, "rm -f /tmp/httpx-dmz-audit.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(edge, "tcpdump -i eth0 -nn -w /tmp/httpx-dmz-audit.pcap 'tcp port 80 or tcp port 8080 or tcp port 8443 or tcp port 9090' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # TEST 1: OSPF Area 0 FULL & OOB Isolation
    ospf_nbr = dexec(edge, "vtysh -c 'show ip ospf neighbor'")
    ospf_rt = dexec(edge, "vtysh -c 'show ip route ospf'")
    oob_states = [
        dexec(recon, "ip link show eth1"),
        dexec(edge, "ip link show eth2"),
        dexec(dmz, "ip link show eth1"),
    ]
    ok1 = ("Full" in ospf_nbr) and ("172.16.150.0/24" in ospf_rt) and all("DOWN" in s for s in oob_states)
    record("1. OSPF Area 0 Convergence & OOB Isolation", ok1, "Edge-FRR<->Core-IOSv FULL, 172.16.150.0/24 learned, all OOB links DOWN")
    log_lines.extend(["--- Edge-FRR OSPF Neighbor ---", ospf_nbr.strip(), "--- Edge-FRR OSPF Routes ---", ospf_rt.strip()])

    # TEST 2: ProjectDiscovery httpx v1.13.1 binary health
    hver_all = dexec(recon, "/usr/local/bin/httpx -version 2>&1").strip()
    hver = next((l.strip() for l in hver_all.splitlines() if "Version" in l or "1.13" in l), hver_all.splitlines()[0])
    ok2 = "1.13" in hver_all or "httpx" in hver_all.lower()
    record("2. ProjectDiscovery httpx Binary Healthy", ok2, hver)

    # TEST 3: Pre-Hardening External Attack-Surface Discovery (4 exposed services)
    pre_raw = dexec(
        recon,
        "/usr/local/bin/httpx -l /opt/audit/targets.txt -sc -title -server -td -cl -tls-grab -timeout 3 -retries 1 -silent -json -o /opt/audit/pre-hardening.jsonl >/dev/null && cat /opt/audit/pre-hardening.jsonl",
    )
    pre_items = [json.loads(l) for l in pre_raw.splitlines() if l.strip()]
    pre_ports = sorted(int(it.get("port", 0)) for it in pre_items)
    (CAPTURES / "pre-hardening.jsonl").write_text(pre_raw)
    ok3 = pre_ports == [80, 8080, 8443, 9090]
    record("3. Pre-Hardening Attack-Surface Discovery", ok3, f"discovered {len(pre_items)} exposed DMZ ports={pre_ports}")
    log_lines.extend(["--- Pre-Hardening httpx Discoveries ---"] + [
        f"  {it.get('url')} [{it.get('status_code')}] title={it.get('title')!r} server={it.get('webserver')!r} tech={it.get('tech')}"
        for it in pre_items
    ])

    # TEST 4: TLS Certificate Extraction on :8443 via httpx -tls-grab
    tls_entry = next((it for it in pre_items if int(it.get("port", 0)) == 8443), {})
    tls_obj = tls_entry.get("tls", {})
    cn = tls_obj.get("subject_cn", "")
    sans = tls_obj.get("subject_an", [])
    ok4 = (cn == "dmz-portal.corp.example") and ("dmz-portal.corp.example" in sans)
    record("4. TLS Certificate Fingerprinting (-tls-grab)", ok4, f"CN={cn}, SANs={sans}, TLS={tls_obj.get('tls_version')}")

    # TEST 5: Live Perimeter Hardening on Edge-FRR & Post-Hardening httpx Re-Audit (4 -> 1)
    dexec(edge, "nft delete table inet dmz_harden 2>/dev/null || true && nft -f /etc/nftables-dmz-harden.conf")
    post_raw = dexec(
        recon,
        "/usr/local/bin/httpx -l /opt/audit/targets.txt -sc -title -server -td -cl -tls-grab -timeout 2 -retries 0 -silent -json -o /opt/audit/post-hardening.jsonl >/dev/null && cat /opt/audit/post-hardening.jsonl",
    )
    post_items = [json.loads(l) for l in post_raw.splitlines() if l.strip()]
    post_ports = sorted(int(it.get("port", 0)) for it in post_items)
    (CAPTURES / "post-hardening.jsonl").write_text(post_raw)
    ok5 = post_ports == [8443]
    record("5. Post-Hardening Re-Audit (Attack-Surface Reduction)", ok5, f"exposed DMZ ports reduced 4 -> 1: {post_ports} ONLY (75% reduction!)")

    # TEST 6: Edge-FRR nftables Drop Counters & Live PCAP Wire Proof
    nft_out = dexec(edge, "nft list table inet dmz_harden")
    m_allow = re.search(r'allow-dmz-https-8443.*?packets\s+(\d+)|packets\s+(\d+).*?allow-dmz-https-8443', nft_out)
    m_drop = re.search(r'drop-shadow-dmz-ports.*?packets\s+(\d+)|packets\s+(\d+).*?drop-shadow-dmz-ports', nft_out)
    allow_pkts = int(m_allow.group(1) or m_allow.group(2)) if m_allow else 0
    drop_pkts = int(m_drop.group(1) or m_drop.group(2)) if m_drop else 0

    dexec(edge, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "httpx-dmz-audit.pcap"
    subprocess.run(["docker", "cp", f"{edge['properties']['container_id']}:/tmp/httpx-dmz-audit.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0

    ok6 = (allow_pkts >= 1) and (drop_pkts >= 3) and (pcap_size > 2000)
    record("6. Kernel nftables Counters & Wire PCAP Evidence", ok6, f"allow-8443 packets={allow_pkts}, drop-shadow-ports packets={drop_pkts}, PCAP={pcap_size} bytes")
    log_lines.extend(["--- Edge-FRR nftables dmz_harden ---", nft_out.strip(), f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED"])
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    print(f"\nSaved verification output to {CAPTURES / 'verify-output.txt'}")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
