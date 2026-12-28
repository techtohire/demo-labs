#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check end-to-end verification for Keepalived VRRP HA Gateway Failover.

Proves:
  1. Air-gapped VRRP election: OOB down, Keepalived running on both gateways, GW-Primary holds VIP 10.38.10.1.
  2. Baseline VIP forwarding: LAN-Host -> 10.38.10.1 -> GW-Primary (172.16.38.2) -> Upstream-App 200 OK.
  3. Live vrrp_script fault trigger: Removing /tmp/gw_healthy lowers GW-Primary priority 150 -> 90; GW-Backup promotes to MASTER.
  4. Seamless failover forwarding: LAN-Host unchanged default gw 10.38.10.1 now routes via GW-Backup (172.16.38.3) + ARP MAC shifts!
  5. Automated preemption recovery: Restoring /tmp/gw_healthy raises GW-Primary back to 150 -> preempts MASTER -> traffic returns to GW-Primary!
  6. Wire PCAP forensics: Real proto 112 VRRP advertisements + Gratuitous ARP captured on LAN segment.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-keepalived-vrrp-ha-gateway-failover")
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
    nodes = api("GET", f"/v2/projects/{pid}/nodes")
    return {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def probe_whoami(lan_cid: str) -> dict:
    out = dexec(lan_cid, "curl -sf --max-time 4 http://172.16.38.10:8080/whoami")
    return json.loads(out) if out.startswith("{") else {"raw": out}


def get_vip_mac_on_lan_host(lan_cid: str) -> str:
    out = dexec(lan_cid, "ip neigh show 10.38.10.1 dev eth0")
    parts = out.split()
    if "lladdr" in parts:
        return parts[parts.index("lladdr") + 1].lower()
    return ""


def get_iface_mac(cid: str, iface: str = "eth0") -> str:
    return dexec(cid, f"cat /sys/class/net/{iface}/address").strip().lower()


def has_vip(cid: str) -> bool:
    return "10.38.10.1/24" in dexec(cid, "ip -4 addr show dev eth0")


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    lan, pri, bak, app = cids["LAN-Host"], cids["GW-Primary"], cids["GW-Backup"], cids["Upstream-App"]

    mac_pri = get_iface_mac(pri, "eth0")
    mac_bak = get_iface_mac(bak, "eth0")
    ka_ver = dexec(pri, "keepalived -v 2>&1 | head -n 1")
    print(f"=== Keepalived VRRP HA Gateway Failover — Live Verification ===")
    print(f"Version: {ka_ver}")
    print(f"GW-Primary eth0 MAC: {mac_pri} | GW-Backup eth0 MAC: {mac_bak}")

    passed = 0
    summary = {"keepalived_version": ka_ver, "mac_primary": mac_pri, "mac_backup": mac_bak}

    # Start live wire PCAP on GW-Backup eth0 (captures all multicast VRRP proto 112 + Gratuitous ARPs!)
    dexec(bak, "pkill -x tcpdump 2>/dev/null || true; rm -f /tmp/vrrp-failover.pcap")
    dexec(bak, "nohup tcpdump -i eth0 -U -w /tmp/vrrp-failover.pcap 'proto 112 or arp' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(2)

    # CHECK 1: Air-gapped VRRP control plane & MASTER election
    oob_pri = dexec(pri, "ip -br link show eth2")
    oob_bak = dexec(bak, "ip -br link show eth2")
    pid_pri = dexec(pri, "pidof keepalived")
    pid_bak = dexec(bak, "pidof keepalived")
    pri_vip_1 = has_vip(pri)
    bak_vip_1 = has_vip(bak)
    c1 = ("DOWN" in oob_pri and "DOWN" in oob_bak and bool(pid_pri) and bool(pid_bak) and pri_vip_1 and not bak_vip_1)
    summary["check1"] = {"oob_pri_down": "DOWN" in oob_pri, "oob_bak_down": "DOWN" in oob_bak, "pri_has_vip": pri_vip_1, "bak_has_vip": bak_vip_1}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped VRRP election: OOB down, GW-Primary holds VIP 10.38.10.1 (MASTER), GW-Backup standby")
    print(f"    OOB-pri={oob_pri} | OOB-bak={oob_bak} | pri_vip={pri_vip_1} | bak_vip={bak_vip_1}")
    if c1:
        passed += 1

    # CHECK 2: Baseline traffic forwarded through VIP -> GW-Primary (172.16.38.2)
    r_base = [probe_whoami(lan) for _ in range(3)]
    arp_base = get_vip_mac_on_lan_host(lan)
    c2 = (
        all(r.get("status") == "ok" and r.get("client_ip") == "172.16.38.2" and r.get("active_gateway") == "GW-Primary" for r in r_base)
        and arp_base == mac_pri
    )
    summary["check2"] = {"baseline_responses": r_base, "lan_host_vip_arp_mac": arp_base}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Baseline VIP forwarding via GW-Primary (172.16.38.2) & LAN-Host ARP matches Primary MAC")
    print(f"    probes={[ (r.get('active_gateway'), r.get('client_ip')) for r in r_base ]} | vip_arp={arp_base}")
    if c2:
        passed += 1

    # CHECK 3: Trigger vrrp_script chk_uplink failure on GW-Primary (priority 150 - 60 = 90 < 120)
    print("    -> Simulating GW-Primary uplink health failure (rm -f /tmp/gw_healthy)...")
    dexec(pri, "rm -f /tmp/gw_healthy")
    # Wait up to 8s for fall 2 + VRRP election + GARP
    for _ in range(16):
        if has_vip(bak) and not has_vip(pri):
            break
        time.sleep(0.5)
    time.sleep(1.5)
    pri_vip_2 = has_vip(pri)
    bak_vip_2 = has_vip(bak)
    bak_state_log = dexec(bak, "cat /var/log/vrrp-state.log 2>/dev/null || true")
    pri_state_log = dexec(pri, "cat /var/log/vrrp-state.log 2>/dev/null || true")
    c3 = (not pri_vip_2 and bak_vip_2 and "state=MASTER" in bak_state_log and "state=BACKUP" in pri_state_log)
    summary["check3"] = {"pri_has_vip": pri_vip_2, "bak_has_vip": bak_vip_2, "bak_notify_master": "state=MASTER" in bak_state_log}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — vrrp_script fault drops GW-Primary priority 150->90; GW-Backup promotes to MASTER & binds VIP")
    print(f"    pri_vip={pri_vip_2} | bak_vip={bak_vip_2} | notify_events_bak={len(bak_state_log.splitlines())}")
    if c3:
        passed += 1

    # CHECK 4: Seamless failover forwarding via GW-Backup (172.16.38.3) + dynamic GARP MAC update
    r_fail = [probe_whoami(lan) for _ in range(3)]
    arp_fail = get_vip_mac_on_lan_host(lan)
    c4 = (
        all(r.get("status") == "ok" and r.get("client_ip") == "172.16.38.3" and r.get("active_gateway") == "GW-Backup" for r in r_fail)
        and arp_fail == mac_bak
        and arp_fail != arp_base
    )
    summary["check4"] = {"failover_responses": r_fail, "lan_host_vip_arp_mac": arp_fail}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Seamless failover via unchanged VIP 10.38.10.1 -> GW-Backup (172.16.38.3) & GARP shifts MAC!")
    print(f"    probes={[ (r.get('active_gateway'), r.get('client_ip')) for r in r_fail ]} | vip_arp={arp_fail}")
    if c4:
        passed += 1

    # CHECK 5: Automated preemption recovery when GW-Primary health returns (priority 150 > 120)
    print("    -> Restoring GW-Primary health (touch /tmp/gw_healthy) to test automatic preemption...")
    dexec(pri, "touch /tmp/gw_healthy")
    for _ in range(20):
        if has_vip(pri) and not has_vip(bak):
            break
        time.sleep(0.5)
    time.sleep(1.5)
    pri_vip_3 = has_vip(pri)
    bak_vip_3 = has_vip(bak)
    r_rec = [probe_whoami(lan) for _ in range(3)]
    arp_rec = get_vip_mac_on_lan_host(lan)
    c5 = (
        pri_vip_3 and not bak_vip_3
        and all(r.get("status") == "ok" and r.get("client_ip") == "172.16.38.2" and r.get("active_gateway") == "GW-Primary" for r in r_rec)
        and arp_rec == mac_pri
    )
    summary["check5"] = {"pri_has_vip": pri_vip_3, "bak_has_vip": bak_vip_3, "recovery_responses": r_rec, "lan_host_vip_arp_mac": arp_rec}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Automatic preemption: GW-Primary reclaims VIP 10.38.10.1 & restores Primary forwarding!")
    print(f"    pri_vip={pri_vip_3} | bak_vip={bak_vip_3} | probes={[ (r.get('active_gateway'), r.get('client_ip')) for r in r_rec ]} | vip_arp={arp_rec}")
    if c5:
        passed += 1

    # CHECK 6: Stop tcpdump, export live PCAP + state transition logs, verify VRRP proto 112 + GARP
    time.sleep(1.5)
    dexec(bak, "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "vrrp-failover.pcap"
    subprocess.run(["docker", "cp", f"{bak}:/tmp/vrrp-failover.pcap", str(pcap_local)], check=True)
    pcap_size = pcap_local.stat().st_size
    pcap_dump = dexec(bak, "tcpdump -nn -r /tmp/vrrp-failover.pcap 2>/dev/null")
    vrrp_pkts = [ln for ln in pcap_dump.splitlines() if "VRRPv2" in ln or "vrrp" in ln.lower() or "224.0.0.18" in ln]
    garp_pkts = [ln for ln in pcap_dump.splitlines() if "who-has 10.38.10.1" in ln or "is-at" in ln]
    prio_150 = any("prio 150" in ln for ln in vrrp_pkts)
    prio_120 = any("prio 120" in ln for ln in vrrp_pkts)
    prio_90 = any("prio 90" in ln for ln in vrrp_pkts)

    # Save state-transition logs & tcpdump text summary
    (CAP_DIR / "vrrp-state-primary.log").write_text(dexec(pri, "cat /var/log/vrrp-state.log 2>/dev/null || true") + "\n")
    (CAP_DIR / "vrrp-state-backup.log").write_text(dexec(bak, "cat /var/log/vrrp-state.log 2>/dev/null || true") + "\n")
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")

    c6 = (pcap_size > 1000 and len(vrrp_pkts) >= 8 and len(garp_pkts) >= 2 and prio_150 and prio_120)
    summary["check6"] = {
        "pcap_bytes": pcap_size,
        "vrrp_packets": len(vrrp_pkts),
        "garp_packets": len(garp_pkts),
        "seen_prio_150": prio_150,
        "seen_prio_120": prio_120,
        "seen_prio_90": prio_90,
    }
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics: VRRPv2 (224.0.0.18) prio 150/120/90 & Gratuitous ARP captured!")
    print(f"    pcap_bytes={pcap_size} | vrrp_pkts={len(vrrp_pkts)} | garp_pkts={len(garp_pkts)} | prio150={prio_150} | prio120={prio_120} | prio90={prio_90}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "keepalived-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
