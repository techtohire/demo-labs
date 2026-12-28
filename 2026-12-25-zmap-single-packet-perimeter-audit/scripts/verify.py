#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for ZMap Single-Packet Subnet Perimeter Audit Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-zmap-single-packet-perimeter-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def get_cids() -> dict:
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def parse_ips(raw: str) -> list[str]:
    return sorted({ln.strip() for ln in raw.splitlines() if ln.strip() and ln.strip()[0].isdigit()})


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    recon, fw, dmz = cids["Recon-ZMap"], cids["Edge-FRR-FW"], cids["DMZ-Subnet-Fleet"]

    ver = dexec(recon, "zmap --version 2>&1 | head -n 1")
    print("=== ZMap Single-Packet Subnet Perimeter Audit & Hardening — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Reset Phase 1 FW policy for idempotent re-runs & resolve gateway MAC
    dexec(
        fw,
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.56.30.0/24 -d 172.16.56.0/24 -p tcp -m multiport --dports 8080,6379 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.56.30.0/24 -d 10.56.20.0/24 -j DROP",
    )
    dexec(recon, "ping -c 1 -W 1 10.56.30.1 >/dev/null 2>&1 || true")
    gw_mac = dexec(recon, "ip neigh show 10.56.30.1 | awk '{print $5}'").strip()

    def run_zmap(cidr: str, port: int, out_file: str) -> list[str]:
        # Allow scanning RFC 1918 lab space by passing an empty blocklist file!
        dexec(
            recon,
            f"rm -f {out_file} && touch /tmp/empty-blocklist.conf && "
            f"zmap -p {port} -i eth0 -S 10.56.30.10 -G {gw_mac} -b /tmp/empty-blocklist.conf "
            f"-r 500 --cooldown-time=2 -o {out_file} {cidr} >/dev/null 2>&1 || true",
        )
        raw = dexec(recon, f"cat {out_file} 2>/dev/null || true")
        return parse_ips(raw)

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ link: ZMap single-packet SYNs across .10, .11, .12!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/zmap-audit.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/zmap-audit.pcap 'tcp and (port 8080 or port 6379)' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & ZMap Redis :6379 sweep of Internal-Core (10.56.20.0/24) finds 0 hosts!
    oob_recon = dexec(recon, "ip -br link show eth1")
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    core_hits = run_zmap("10.56.20.8/29", 6379, "/tmp/core-redis.csv")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_core = any("10.56.20.0/24" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_recon and "DOWN" in oob_dmz and core_hits == [] and drop_core)
    summary["check1"] = {"oob_down": ("DOWN" in oob_recon and "DOWN" in oob_dmz), "core_redis_hits": core_hits, "fw_drop_core": drop_core}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops ZMap sweep toward Internal-Core (:6379)!")
    print(f"    OOB-recon={oob_recon} | core_hits={core_hits} | fw_drop_core={drop_core}")
    if c1:
        passed += 1

    # CHECK 2: Phase 1 ZMap -p 6379 catches ALL 3 exposed shadow Redis DMZ IPs [.10, .11, .12]!
    p1_redis = run_zmap("172.16.56.8/29", 6379, "/tmp/p1-redis.csv")
    (CAP_DIR / "zmap-phase1-redis.csv").write_text("\n".join(p1_redis) + "\n")
    expected_dmz = ["172.16.56.10", "172.16.56.11", "172.16.56.12"]
    c2 = (p1_redis == expected_dmz)
    summary["check2"] = {"phase1_redis_exposed_ips": p1_redis}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 ZMap caught all 3 shadow Redis DMZ hosts (.10, .11, .12)!")
    print(f"    phase1_redis_ips={p1_redis}")
    if c2:
        passed += 1

    # CHECK 3: Phase 1 ZMap -p 8080 confirms all 3 legitimate public web DMZ hosts [.10, .11, .12]!
    p1_web = run_zmap("172.16.56.8/29", 8080, "/tmp/p1-web.csv")
    (CAP_DIR / "zmap-phase1-web.csv").write_text("\n".join(p1_web) + "\n")
    c3 = (p1_web == expected_dmz)
    summary["check3"] = {"phase1_web_ips": p1_web}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Phase 1 ZMap mapped all 3 legitimate DMZ web hosts (:8080)!")
    print(f"    phase1_web_ips={p1_web}")
    if c3:
        passed += 1

    # PHASE 2 HARDENING: Block Redis :6379 across entire DMZ 172.16.56.0/24; keep :8080 ONLY!
    print("-> Deploying Phase 2 Hardened Edge-FRR-FW Policy (ALLOW :8080 ONLY; DROP Redis :6379 across 172.16.56.0/24)...")
    dexec(
        fw,
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.56.30.0/24 -d 172.16.56.0/24 -p tcp --dport 8080 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.56.30.0/24 -d 172.16.56.0/24 -p tcp --dport 6379 -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.56.30.0/24 -d 10.56.20.0/24 -j DROP",
    )

    # CHECK 4: Phase 2 ZMap -p 6379 proves Redis exposure dropped 3 -> 0 across DMZ subnet!
    p2_redis = run_zmap("172.16.56.8/29", 6379, "/tmp/p2-redis.csv")
    (CAP_DIR / "zmap-phase2-redis.csv").write_text("\n".join(p2_redis) + "\n")
    c4 = (p2_redis == [])
    summary["check4"] = {"phase2_redis_exposed_ips": p2_redis}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 ZMap verified shadow Redis exposure cut 3 -> 0 across DMZ!")
    print(f"    phase2_redis_ips={p2_redis}")
    if c4:
        passed += 1

    # CHECK 5: Phase 2 ZMap -p 8080 still finds all 3 web hosts + curl verifies HTTP 200 OK!
    p2_web = run_zmap("172.16.56.8/29", 8080, "/tmp/p2-web.csv")
    web_http = dexec(recon, "curl -sS -o /dev/null -w '%{http_code}' http://172.16.56.10:8080/")
    c5 = (p2_web == expected_dmz and web_http == "200")
    summary["check5"] = {"phase2_web_ips": p2_web, "public_8080_http": web_http}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Public Web (:8080) stays up on all 3 IPs + HTTP 200 OK!")
    print(f"    phase2_web_ips={p2_web} | http_8080={web_http}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (ZMap single-packet SYNs across .10, .11, .12!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "zmap-audit.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/zmap-audit.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/zmap-audit.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    syn_pkts = sum(1 for ln in lines if "Flags [S]" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 2000 and len(lines) >= 25 and syn_pkts >= 9)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "syn_pkts": syn_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live ZMap single-packet SYNs across DMZ subnet!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={len(lines)} | syn_pkts={syn_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "zmap-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
