#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Nmap SYN, Service-Version & NSE Perimeter Firewall Audit Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nmap-syn-nse-perimeter-firewall-audit")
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


def parse_nmap_xml(xml_text: str) -> dict:
    root = ET.fromstring(xml_text)
    ports = {}
    for p in root.findall(".//port"):
        portid = int(p.attrib["portid"])
        st = p.find("state").attrib["state"]
        svc_el = p.find("service")
        svc = svc_el.attrib.get("name", "") if svc_el is not None else ""
        prod = svc_el.attrib.get("product", "") if svc_el is not None else ""
        scripts = {s.attrib["id"]: s.attrib.get("output", "").strip() for s in p.findall("script")}
        ports[portid] = {"state": st, "service": svc, "product": prod, "scripts": scripts}
    return ports


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    recon, fw, dmz = cids["Recon-Nmap"], cids["Edge-FRR-FW"], cids["DMZ-Services"]

    ver = dexec(recon, "nmap --version | head -n 1")
    print("=== Nmap SYN, Service-Version & NSE Perimeter Firewall Audit — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Ensure Phase 1 over-permissive DMZ rule is active so verify.py is 100% idempotent across re-runs!
    dexec(
        fw,
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.47.30.0/24 -d 172.16.47.10 -p tcp -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.47.30.0/24 -d 10.47.20.0/24 -j DROP",
    )

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ link: SYN, SYN-ACK, RST & NSE probes!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/nmap-audit.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/nmap-audit.pcap 'tcp and host 172.16.47.10' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & Direct WAN Nmap scan against Internal-Core (10.47.20.10:5432) FILTERED by FW!
    oob_recon = dexec(recon, "ip -br link show eth1")
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    core_xml = dexec(recon, "nmap -n -Pn -sS -p 5432 --max-retries 1 --host-timeout 5s -oX - 10.47.20.10")
    core_ports = parse_nmap_xml(core_xml) if "<nmaprun" in core_xml else {}
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_core = any("10.47.20.0/24" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_recon and "DOWN" in oob_dmz and core_ports.get(5432, {}).get("state") == "filtered" and drop_core)
    summary["check1"] = {"oob_down": ("DOWN" in oob_recon and "DOWN" in oob_dmz), "core_5432_state": core_ports.get(5432, {}).get("state"), "fw_drop_core": drop_core}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW filters WAN scan toward Internal-Core (:5432)!")
    print(f"    OOB-recon={oob_recon} | core_5432={core_ports.get(5432, {}).get('state')} | fw_drop_core={drop_core}")
    if c1:
        passed += 1

    # CHECK 2: Phase 1 Over-Permissive FW — Nmap -sS discovers ALL 4 DMZ ports OPEN (8080, 2222, 6379, 9000)!
    p1_xml = dexec(recon, "nmap -n -Pn -sS -sV --version-intensity 2 --script http-title,banner -p 8080,2222,6379,9000 -oX - 172.16.47.10")
    (CAP_DIR / "nmap-phase1-exposed.xml").write_text(p1_xml + "\n")
    p1 = parse_nmap_xml(p1_xml) if "<nmaprun" in p1_xml else {}
    p1_open = sorted(pt for pt, info in p1.items() if info["state"] == "open")
    c2 = (p1_open == [2222, 6379, 8080, 9000])
    summary["check2"] = {"phase1_open_ports": p1_open}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 Nmap -sS exposes all 4 over-permitted DMZ ports (2222, 6379, 8080, 9000)!")
    print(f"    phase1_open_ports={p1_open}")
    if c2:
        passed += 1

    # CHECK 3: Phase 1 Nmap -sV + NSE scripts fingerprint Corp Public Portal, OpenSSH 8.9p1 & Redis NOAUTH!
    title_8080 = p1.get(8080, {}).get("scripts", {}).get("http-title", "")
    ssh_ok = ("ssh" in p1.get(2222, {}).get("service", "") or "OpenSSH" in p1.get(2222, {}).get("product", "") or "OpenSSH" in str(p1.get(2222, {}).get("scripts", {})))
    redis_ok = ("NOAUTH" in str(p1.get(6379, {}).get("scripts", {})) or "redis" in p1.get(6379, {}).get("service", ""))
    c3 = ("Corp Public Portal" in title_8080 and ssh_ok and redis_ok)
    summary["check3"] = {"http_title_8080": title_8080, "ssh_2222_fingerprinted": ssh_ok, "redis_6379_fingerprinted": redis_ok}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Nmap -sV & NSE fingerprinted HTTP title, OpenSSH :2222 & Redis :6379!")
    print(f"    http_title='{title_8080}' | ssh_2222={ssh_ok} | redis_6379={redis_ok}")
    if c3:
        passed += 1

    # PHASE 2 HARDENING: Tighten Edge-FRR-FW strictly to TCP/8080 ONLY on DMZ-Services!
    print("-> Deploying Phase 2 Hardened Edge-FRR-FW Policy (ALLOW TCP/8080 ONLY; DROP :2222, :6379, :9000)...")
    dexec(
        fw,
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.47.30.0/24 -d 172.16.47.10 -p tcp --dport 8080 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.47.30.0/24 -d 172.16.47.10 -p tcp -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.47.30.0/24 -d 10.47.20.0/24 -j DROP",
    )

    # CHECK 4: Phase 2 Hardened Nmap -sS -sV proves ONLY 8080 open; 2222, 6379, 9000 all FILTERED!
    p2_xml = dexec(recon, "nmap -n -Pn -sS -sV --version-intensity 2 --max-retries 1 -p 8080,2222,6379,9000 -oX - 172.16.47.10")
    (CAP_DIR / "nmap-phase2-hardened.xml").write_text(p2_xml + "\n")
    p2 = parse_nmap_xml(p2_xml) if "<nmaprun" in p2_xml else {}
    p2_open = sorted(pt for pt, info in p2.items() if info["state"] == "open")
    p2_filt = sorted(pt for pt, info in p2.items() if info["state"] == "filtered")
    c4 = (p2_open == [8080] and p2_filt == [2222, 6379, 9000])
    summary["check4"] = {"phase2_open_ports": p2_open, "phase2_filtered_ports": p2_filt}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 Nmap confirms attack surface cut 4 -> 1 ([8080] open; [2222, 6379, 9000] filtered)!")
    print(f"    phase2_open={p2_open} | phase2_filtered={p2_filt}")
    if c4:
        passed += 1

    # CHECK 5: Public HTTP :8080 remains healthy (200 OK) while direct curl to :9000 admin API is blocked!
    pub_code = dexec(recon, "curl -sS -o /dev/null -w '%{http_code}' http://172.16.47.10:8080/")
    adm_res = dexec(recon, "curl -sf --max-time 2 http://172.16.47.10:9000/ >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    c5 = (pub_code == "200" and adm_res == "BLOCKED")
    summary["check5"] = {"public_8080_http": pub_code, "admin_9000_status": adm_res}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Public Portal :8080 healthy (HTTP 200) while Admin API :9000 stays BLOCKED!")
    print(f"    public_8080={pub_code} | admin_9000={adm_res}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 proving SYN scan, service probes & Phase 2 cut!
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "nmap-audit.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/nmap-audit.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/nmap-audit.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    syn_pkts = sum(1 for ln in pcap_dump.splitlines() if "Flags [S]" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 5000 and total_pkts >= 50 and syn_pkts >= 10)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "syn_pkts": syn_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics captures live Nmap SYN & NSE service-probe traffic!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | syn_pkts={syn_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "nmap-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
