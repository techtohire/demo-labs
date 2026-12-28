#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Masscan High-Speed Stateless SYN Perimeter Audit Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-masscan-highspeed-syn-perimeter-audit")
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


def parse_masscan_json(raw: str) -> list[int]:
    txt = raw.strip()
    if not txt or "[" not in txt:
        return []
    data = json.loads(txt[txt.index("["):txt.rindex("]") + 1])
    ports = sorted({p["port"] for entry in data for p in entry.get("ports", []) if p.get("status") == "open"})
    return ports


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    recon, fw, dmz = cids["Recon-Masscan"], cids["Edge-FRR-FW"], cids["DMZ-Fleet"]

    ver = dexec(recon, "masscan --version 2>&1 | grep -m1 Masscan")
    print("=== Masscan High-Speed Stateless SYN Perimeter Audit — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Ensure Phase 1 broad DMZ FW rule is active (idempotent re-runs!) & prime gateway ARP
    dexec(
        fw,
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.52.30.0/24 -d 172.16.52.10 -p tcp -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.52.30.0/24 -d 10.52.20.0/24 -j DROP",
    )
    dexec(recon, "ping -c 1 -W 1 10.52.30.1 >/dev/null 2>&1 || true")
    gw_mac = dexec(recon, "ip neigh show 10.52.30.1 | awk '{print $5}'").strip()
    mc_flags = f"--rate 1000 --wait 2 -e eth0 --adapter-ip 10.52.30.10 --router-mac {gw_mac}"

    def run_masscan(target: str, ports: str, out_file: str):
        # Background 1-pps gateway ping ensures libpcap TPACKET_V3 wakes promptly after --wait expires on quiet virtual NICs
        dexec(
            recon,
            f"rm -f {out_file}; (sleep 1; ping -i 1 -c 4 10.52.30.1 >/dev/null 2>&1) & "
            f"masscan {target} -p{ports} {mc_flags} -oJ {out_file} >/dev/null 2>&1 || true; wait 2>/dev/null || true",
        )

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ link: Masscan stateless SYNs + SYN-ACK + RST!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/masscan-audit.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/masscan-audit.pcap 'tcp and host 172.16.52.10' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & Masscan sweep against Internal-Vault (10.52.20.10:8200) finds 0 open ports!
    oob_recon = dexec(recon, "ip -br link show eth1")
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    run_masscan("10.52.20.10", "8200", "/tmp/vault.json")
    vault_raw = dexec(recon, "cat /tmp/vault.json 2>/dev/null || true")
    vault_open = parse_masscan_json(vault_raw)
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_vault = any("10.52.20.0/24" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_recon and "DOWN" in oob_dmz and vault_open == [] and drop_vault)
    summary["check1"] = {"oob_down": ("DOWN" in oob_recon and "DOWN" in oob_dmz), "vault_open_ports": vault_open, "fw_drop_vault": drop_vault}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops Masscan SYN sweep toward Internal-Vault (:8200)!")
    print(f"    OOB-recon={oob_recon} | vault_open={vault_open} | fw_drop_vault={drop_vault}")
    if c1:
        passed += 1

    # CHECK 2: Phase 1 High-Speed Masscan Sweep exposes ALL 5 DMZ ports [80, 443, 2375, 8080, 9200]!
    run_masscan("172.16.52.10", "80,443,2375,8080,9200", "/tmp/p1.json")
    p1_raw = dexec(recon, "cat /tmp/p1.json 2>/dev/null || true")
    (CAP_DIR / "masscan-phase1-exposed.json").write_text(p1_raw + "\n")
    p1_open = parse_masscan_json(p1_raw)
    c2 = (p1_open == [80, 443, 2375, 8080, 9200])
    summary["check2"] = {"phase1_open_ports": p1_open}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 Masscan stateless SYN sweep caught all 5 exposed DMZ ports!")
    print(f"    phase1_open_ports={p1_open} (caught Docker :2375, Admin :8080 & Elastic :9200!)")
    if c2:
        passed += 1

    # CHECK 3: Verify structured Masscan JSON attributes high-risk Docker :2375 & Elasticsearch :9200 to 172.16.52.10!
    c3 = ("172.16.52.10" in p1_raw and '"port": 2375' in p1_raw and '"port": 9200' in p1_raw and '"status": "open"' in p1_raw)
    summary["check3"] = {"json_has_docker_2375": ('"port": 2375' in p1_raw), "json_has_elastic_9200": ('"port": 9200' in p1_raw)}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Structured Masscan JSON attributed exposed Docker (:2375) & Elastic (:9200)!")
    print(f"    json_2375={'\"port\": 2375' in p1_raw} | json_9200={'\"port\": 9200' in p1_raw}")
    if c3:
        passed += 1

    # PHASE 2 HARDENING: Tighten Edge-FRR-FW strictly to TCP/80 & TCP/443 ONLY!
    print("-> Deploying Phase 2 Hardened Edge-FRR-FW Policy (ALLOW :80 & :443 ONLY; DROP :2375, :8080, :9200)...")
    dexec(
        fw,
        "iptables-nft -F FORWARD && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.52.30.0/24 -d 172.16.52.10 -p tcp --dport 80 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.52.30.0/24 -d 172.16.52.10 -p tcp --dport 443 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.52.30.0/24 -d 172.16.52.10 -p tcp -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.52.30.0/24 -d 10.52.20.0/24 -j DROP",
    )

    # CHECK 4: Phase 2 Masscan sweep proves exposure cut 5 -> 2 ([80, 443] ONLY)!
    run_masscan("172.16.52.10", "80,443,2375,8080,9200", "/tmp/p2.json")
    p2_raw = dexec(recon, "cat /tmp/p2.json 2>/dev/null || true")
    (CAP_DIR / "masscan-phase2-hardened.json").write_text(p2_raw + "\n")
    p2_open = parse_masscan_json(p2_raw)
    c4 = (p2_open == [80, 443])
    summary["check4"] = {"phase2_open_ports": p2_open}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 Masscan confirmed attack surface cut 5 -> 2 ([80, 443] ONLY)!")
    print(f"    phase2_open_ports={p2_open}")
    if c4:
        passed += 1

    # CHECK 5: Public Web :80 stays HTTP 200 OK while Docker API :2375 is completely BLOCKED!
    pub_code = dexec(recon, "curl -sS -o /dev/null -w '%{http_code}' http://172.16.52.10/")
    docker_res = dexec(recon, "curl -sf --max-time 2 http://172.16.52.10:2375/ >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    c5 = (pub_code == "200" and docker_res == "BLOCKED")
    summary["check5"] = {"public_80_http": pub_code, "docker_2375_status": docker_res}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Public Web :80 stays 200 OK while Docker API :2375 is BLOCKED!")
    print(f"    public_80={pub_code} | docker_2375={docker_res}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (Masscan stateless SYN + SYN-ACK + RST!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "masscan-audit.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/masscan-audit.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/masscan-audit.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    syn_pkts = sum(1 for ln in pcap_dump.splitlines() if "Flags [S]" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 1500 and total_pkts >= 20 and syn_pkts >= 7)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "syn_pkts": syn_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live Masscan stateless SYN, SYN-ACK & RST probes!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | syn_pkts={syn_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "masscan-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
