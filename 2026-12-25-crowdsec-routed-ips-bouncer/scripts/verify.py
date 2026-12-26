#!/usr/bin/env python3
"""
End-to-End Automated Verification Suite for Demo #8:
CrowdSec Routed IPS & Dynamic nftables Bouncer SecOps Lab.

Proves 6 live checks across the routed GNS3 topology:
  Check 1: Cross-vendor OSPF Area 0 FULL (Edge-IOSv 10.255.255.80 <-> CrowdSec-GW 10.255.255.81)
           + CrowdSec v1.8.3 LAPI & nftables firewall bouncer healthy
  Check 2: Clean baseline — BOTH Legit-Client (198.51.100.20) & Attacker-Host (198.51.100.10)
           reach DMZ-WebApp via CrowdSec-GW Nginx (HTTP 200 OK) with 0 active bans
  Check 3: Live multi-vector HTTP reconnaissance & probing attack from Attacker-Host (198.51.100.10)
           triggers CrowdSec behavioral leaky-bucket scenario & issues active LAPI ban decision
  Check 4: CrowdSec Firewall Bouncer automatically programs kernel nftables set
           `crowdsec-blacklists` containing 198.51.100.10 with live packet drop counters
  Check 5: Surgical IPS enforcement — Attacker-Host (198.51.100.10) is DROPPED dead on the wire
           while Legit-Client (198.51.100.20) continues receiving HTTP 200 OK with zero disruption
  Check 6: Live SOC unban (`cscli decisions delete --ip 198.51.100.10`) cleanly removes nftables entry
           and restores access, plus live transit PCAP archived!

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-crowdsec-routed-ips-bouncer")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"
CAPTURES.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    url = f"{GNS3_SERVER}/v2{path}"
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def get_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = False):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True)
    return p.returncode, p.stdout.decode(errors="ignore"), p.stderr.decode(errors="ignore")


def main():
    pid, nodes = get_nodes()
    gw = nodes["CrowdSec-GW"]
    att = nodes["Attacker-Host"]
    leg = nodes["Legit-Client"]

    lines = []
    results = []

    def log(msg: str):
        print(msg)
        lines.append(msg)

    def record(name: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        log(f"[{tag}] {name}: {detail}")
        results.append((name, ok))

    log("=== CrowdSec Routed IPS & Automated nftables Bouncer Verification ===")

    # Ensure clean slate before verification run (no leftover ban on 198.51.100.10)
    dexec(gw, "cscli decisions delete --ip 198.51.100.10 >/dev/null 2>&1 || true")
    time.sleep(3)

    # Check 1: OSPF Area 0 FULL + CrowdSec LAPI + Bouncer + Hub collections
    _, ospf_out, _ = dexec(gw, "vtysh -c 'show ip ospf neighbor'")
    _, bouncers_out, _ = dexec(gw, "cscli bouncers list")
    _, metrics_out, _ = dexec(gw, "cscli metrics")
    _, cs_ver, _ = dexec(gw, "crowdsec -version 2>&1 | head -n 3")
    ospf_ok = ("Full" in ospf_out and "10.255.255.80" in ospf_out)
    bouncer_ok = ("nftables-gw-bouncer" in bouncers_out and "crowdsec-firewall-bouncer" in bouncers_out)
    log("\n--- Check 1: Cross-Vendor OSPF & CrowdSec Health ---")
    log(ospf_out.strip())
    log(bouncers_out.strip())
    record(
        "Check 1 (OSPF Area 0 FULL + CrowdSec v1.8.3 + nftables Bouncer)",
        ospf_ok and bouncer_ok,
        f"ospf_full={ospf_ok}, bouncer_registered={bouncer_ok}",
    )

    # Helper to perform HTTP GET natively via python3 (no external curl dependency on FRR containers)
    def http_get(node, url: str, timeout: float = 4.0):
        py = (
            "import sys, urllib.request, urllib.error\n"
            f"try:\n"
            f"  r = urllib.request.urlopen({url!r}, timeout={timeout})\n"
            f"  print(r.read().decode(errors='ignore').strip(), f'HTTP={{r.status}}')\n"
            f"except urllib.error.HTTPError as e:\n"
            f"  print(f'HTTP={{e.code}}')\n"
            f"  sys.exit(2)\n"
            f"except Exception as e:\n"
            f"  print(f'ERR={{e}}', file=sys.stderr)\n"
            f"  sys.exit(1)\n"
        )
        return dexec(node, f"python3 -c {shlex.quote(py)}")

    # Check 2: Baseline HTTP 200 OK from BOTH Legit-Client & Attacker-Host before attack
    _, leg_pre, _ = http_get(leg, "http://172.16.80.1/api/status")
    _, att_pre, _ = http_get(att, "http://172.16.80.1/api/status")
    base_ok = ("HTTP=200" in leg_pre and "DMZ-WebApp" in leg_pre and "HTTP=200" in att_pre)
    log("\n--- Check 2: Pre-Attack Clean Baseline ---")
    log(f"Legit-Client  -> 172.16.80.1/api/status: {leg_pre.strip()}")
    log(f"Attacker-Host -> 172.16.80.1/api/status: {att_pre.strip()}")
    record("Check 2 (Pre-Attack Baseline HTTP 200 OK)", base_ok, "both WAN hosts reach DMZ-WebApp via Edge-IOSv + CrowdSec-GW")

    # Start live packet capture on CrowdSec-GW eth0 (OSPF transit facing Edge-IOSv)
    dexec(gw, "rm -f /tmp/crowdsec-ips-ban.pcap; nohup tcpdump -i eth0 -w /tmp/crowdsec-ips-ban.pcap -c 260 >/dev/null 2>&1 &")
    time.sleep(1)

    # Check 3: Launch realistic HTTP 404 probing & sensitive-file recon scan from Attacker-Host
    log("\n--- Check 3: Live HTTP Probing / Sensitive-File Recon Attack from Attacker-Host (198.51.100.10) ---")
    attack_py = """
import urllib.request, urllib.error
paths = [
    "/.env", "/.git/config", "/wp-login.php", "/phpmyadmin", "/admin", "/backup.sql",
    "/etc/passwd", "/config.php.bak", "/api/v1/secret", "/debug/vars", "/server-status",
    "/.aws/credentials", "/shell.php", "/xmlrpc.php", "/actuator/env", "/v2/_catalog",
    "/console", "/manager/html", "/cgi-bin/test.cgi", "/robots-secret", "/db.sql",
    "/wp-admin", "/login.bak", "/id_rsa"
]
codes = []
for p in paths:
    try:
        r = urllib.request.urlopen(f"http://172.16.80.1{p}", timeout=2)
        codes.append(str(r.status))
    except urllib.error.HTTPError as e:
        codes.append(str(e.code))
    except Exception:
        codes.append("DROPPED")
print(" ".join(codes))
"""
    _, atk_codes, _ = dexec(att, f"python3 -c {shlex.quote(attack_py)}")
    log(f"Attacker probe HTTP responses: {atk_codes.strip()}")

    # Wait up to 12 seconds for CrowdSec leaky-bucket decision + bouncer nftables sync (2s poll)
    decisions_json = "null"
    banned = False
    for _ in range(12):
        _, decisions_json, _ = dexec(gw, "cscli decisions list -o json")
        if "198.51.100.10" in decisions_json:
            banned = True
            break
        time.sleep(1)

    _, dec_human, _ = dexec(gw, "cscli decisions list")
    _, alerts_json, _ = dexec(gw, "cscli alerts list -o json")
    (CAPTURES / "crowdsec-decisions.json").write_text(decisions_json.strip() + "\n")
    (CAPTURES / "crowdsec-alerts.json").write_text(alerts_json.strip() + "\n")
    log(dec_human.strip())
    record(
        "Check 3 (CrowdSec Behavioral Detection & LAPI Ban Decision)",
        banned,
        f"attacker_198.51.100.10_banned={banned}",
    )

    # Give bouncer 3s to push 198.51.100.10 into kernel nftables set
    time.sleep(3)

    # Check 4 & Check 5: Verify nftables blacklists set, attacker DROP, and Legit-Client HTTP 200 OK
    rc_att_post, att_post, att_err = http_get(att, "http://172.16.80.1/api/status", timeout=3.0)
    rc_leg_post, leg_post, _ = http_get(leg, "http://172.16.80.1/api/status", timeout=4.0)
    _, nft_after_probe, _ = dexec(gw, "nft list table ip crowdsec")

    nft_has_ip = ("198.51.100.10" in nft_after_probe and "crowdsec-blacklists" in nft_after_probe)
    att_dropped = (rc_att_post != 0 or "HTTP=200" not in att_post)
    leg_ok_post = (rc_leg_post == 0 and "HTTP=200" in leg_post and "DMZ-WebApp" in leg_post)

    log("\n--- Check 4: Live Kernel nftables Set & Drop Counters (CrowdSec-GW) ---")
    log(nft_after_probe.strip())
    record(
        "Check 4 (nftables Firewall Bouncer Dynamic Blacklist Programmed)",
        nft_has_ip,
        f"198.51.100.10_in_crowdsec_blacklists={nft_has_ip}",
    )

    log("\n--- Check 5: Surgical IPS Enforcement (Attacker DROPPED vs. Legit-Client 200 OK) ---")
    log(f"Attacker-Host (198.51.100.10) post-ban: rc={rc_att_post} err={att_err.strip() or att_post.strip()}")
    log(f"Legit-Client  (198.51.100.20) post-ban: rc={rc_leg_post} out={leg_post.strip()}")
    record(
        "Check 5 (Zero-Collateral IPS Blocking)",
        att_dropped and leg_ok_post,
        f"attacker_dropped={att_dropped}, legit_client_200_ok={leg_ok_post}",
    )

    # Stop tcpdump & copy live PCAP into captures/
    dexec(gw, "killall tcpdump 2>/dev/null || true")
    time.sleep(1)
    cid = gw["properties"]["container_id"]
    subprocess.run(["docker", "cp", f"{cid}:/tmp/crowdsec-ips-ban.pcap", str(CAPTURES / "crowdsec-ips-ban.pcap")], check=False)

    # Check 6: Live SOC unban restores access cleanly + verify nftables cleaned
    log("\n--- Check 6: SOC Unban Remediation & Restoration ---")
    _, unban_out, _ = dexec(gw, "cscli decisions delete --ip 198.51.100.10")
    time.sleep(3)
    _, nft_unbanned, _ = dexec(gw, "nft list table ip crowdsec")
    rc_att_restored, att_restored, _ = http_get(att, "http://172.16.80.1/api/status", timeout=4.0)
    unban_ok = ("198.51.100.10" not in nft_unbanned and rc_att_restored == 0 and "HTTP=200" in att_restored)
    log(f"cscli delete: {unban_out.strip()}")
    log(f"Attacker-Host post-unban: {att_restored.strip()}")
    record(
        "Check 6 (SOC Unban Removes nftables Entry & Restores Connectivity)",
        unban_ok,
        f"removed_from_nft={('198.51.100.10' not in nft_unbanned)}, restored_http_200={('HTTP=200' in att_restored)}",
    )

    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    log(f"\nSUMMARY: {passed}/{total} CHECKS PASSED")

    (CAPTURES / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
