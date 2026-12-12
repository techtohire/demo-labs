#!/usr/bin/env python3
"""Lab-Only Suspicious Activity Simulator for Wazuh SIEM + 2 Ubuntu Desktop GNS3 Agents.

Targets strictly our isolated GNS3 Ubuntu Desktop containers on RFC 5737 subnet 192.0.2.0/24:
  - ubuntu-desktop-01 (192.0.2.21): SSH brute force + Real-Time FIM file tampering
  - ubuntu-desktop-02 (192.0.2.22): Unauthorized sudo + Backdoor local user + Custom SOC rule
"""
from __future__ import annotations

import argparse
import base64
import json
import ssl
import subprocess
import time
import urllib.request


def _cid(name: str) -> str:
    out = subprocess.check_output(["docker", "ps", "--format", "{{.ID}} {{.Names}}"], text=True)
    for ln in out.splitlines():
        if name in ln:
            return ln.split(" ", 1)[0]
    raise RuntimeError(f"GNS3 container '{name}' not running")


def _exec(name: str, cmd: str) -> str:
    p = subprocess.run(["docker", "exec", _cid(name), "bash", "-lc", cmd], capture_output=True, text=True)
    return (p.stdout + p.stderr).strip()


def scenario_ssh_bruteforce() -> None:
    print("[SCENARIO 1] Simulating SSH brute force from ubuntu-desktop-02 (192.0.2.22) -> ubuntu-desktop-01 (192.0.2.21)...")
    for i in range(1, 9):
        user = f"badactor{i}" if i <= 4 else "root"
        _exec(
            "ubuntu-desktop-02",
            f"sshpass -p 'WrongPass{i}!' ssh -o StrictHostKeyChecking=no -o ConnectTimeout=2 "
            f"-o PreferredAuthentications=password -o PubkeyAuthentication=no {user}@192.0.2.21 exit 2>&1 || true",
        )
        print(f"  [ATTEMPT {i:02d}/08] ssh {user}@192.0.2.21 -> Authentication failed")
        time.sleep(0.15)
    print("  -> Tail of /var/log/auth.log on ubuntu-desktop-01:")
    print(_exec("ubuntu-desktop-01", "grep -E 'Failed password|Invalid user' /var/log/auth.log | tail -n 5"))


def scenario_fim_tampering() -> None:
    print("[SCENARIO 2] Triggering Real-Time File Integrity Monitoring (FIM) on ubuntu-desktop-01 (/opt/finance-app)...")
    print("  1) Creating unauthorized file /opt/finance-app/staged_payload.sh ...")
    _exec("ubuntu-desktop-01", "printf '#!/bin/sh\\necho lab-fim-created\\n' > /opt/finance-app/staged_payload.sh")
    time.sleep(2)
    print("  2) Modifying monitored file /opt/finance-app/config.env ...")
    _exec("ubuntu-desktop-01", "echo 'UNAUTHORIZED_ENDPOINT=203.0.113.99' >> /opt/finance-app/config.env")
    time.sleep(2)
    print("  -> Current files & checksums in /opt/finance-app on ubuntu-desktop-01:")
    print(_exec("ubuntu-desktop-01", "ls -la /opt/finance-app && sha256sum /opt/finance-app/*"))


def scenario_sudo_and_backdoor_user() -> None:
    print("[SCENARIO 3] Simulating unauthorized sudo & local backdoor user persistence on ubuntu-desktop-02...")
    print("  1) Unprivileged desktop user 'analyst' attempting unauthorized sudo...")
    out = _exec("ubuntu-desktop-02", "su - analyst -c 'echo LabUser2026! | sudo -S cat /etc/shadow' 2>&1 || true")
    print("    " + out.replace("\n", "\n    "))
    time.sleep(1.5)
    print("  2) Creating suspicious local persistence user 'svc_backdoor'...")
    _exec("ubuntu-desktop-02", "id svc_backdoor >/dev/null 2>&1 && userdel -r svc_backdoor 2>/dev/null || true")
    _exec("ubuntu-desktop-02", "useradd -m -s /bin/bash svc_backdoor && usermod -aG sudo svc_backdoor")
    print("  -> Tail of /var/log/auth.log on ubuntu-desktop-02:")
    print(_exec("ubuntu-desktop-02", "grep -E 'NOT in sudoers|new user|svc_backdoor' /var/log/auth.log | tail -n 6"))


def scenario_custom_rule() -> None:
    print("[SCENARIO 4] Triggering Custom Wazuh SOC Rules (100101 Level 12 & 100102 Level 10) on ubuntu-desktop-02...")
    _exec("ubuntu-desktop-02", "logger -t secops-audit 'LAB_SUSPICIOUS_RECON curl-pipe-sh-sim src=192.0.2.22 dst=203.0.113.99'")
    time.sleep(1)
    _exec("ubuntu-desktop-02", "logger -t secops-audit 'LAB_CREDENTIAL_ACCESS user=analyst file=/opt/finance-app/config.env'")
    print("  -> Emitted syslog audit events on ubuntu-desktop-02:")
    print(_exec("ubuntu-desktop-02", "grep -E 'LAB_SUSPICIOUS_RECON|LAB_CREDENTIAL_ACCESS' /var/log/syslog | tail -n 4"))


def query_wazuh_alerts() -> None:
    print("[WAZUH INDEXER] Querying live indexed alerts (Level >= 5, excluding baseline SCA)...")
    ctx = ssl._create_unverified_context()
    q = json.dumps({
        "size": 100,
        "sort": [{"timestamp": {"order": "desc"}}],
        "query": {"bool": {"must": [{"range": {"rule.level": {"gte": 5}}}], "must_not": [{"term": {"rule.groups": "sca"}}]}},
        "_source": ["agent.name", "agent.ip", "rule.id", "rule.level", "rule.description", "rule.mitre.id"],
    }).encode()
    auth = base64.b64encode(b"admin:SecretPassword").decode()
    req = urllib.request.Request(
        "https://127.0.0.1:9200/wazuh-alerts-*/_search",
        data=q,
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
    )
    data = json.loads(urllib.request.urlopen(req, context=ctx, timeout=15).read().decode())
    hits = data.get("hits", {}).get("hits", [])
    total = data.get("hits", {}).get("total", {}).get("value", 0)
    seen, rows = set(), []
    for h in hits:
        s = h.get("_source", {})
        r, a = s.get("rule", {}), s.get("agent", {})
        key = (a.get("name"), r.get("id"))
        if key in seen:
            continue
        seen.add(key)
        rows.append((a.get("name", ""), a.get("ip", ""), str(r.get("id", "")), int(r.get("level", 0)),
                     ",".join(r.get("mitre", {}).get("id", [])), r.get("description", "")))
    rows.sort(key=lambda x: (x[0], -x[3], x[2]))
    print(f"Total Level 5+ Security Alerts: {total} ({len(rows)} distinct rules across 2 agents)\n")
    print(f"{'AGENT':18s} {'IP':11s} {'RULE':6s} {'LVL':3s} {'MITRE':18s} DESCRIPTION")
    print("-" * 112)
    for ag, ip, rid, lvl, mitre, desc in rows:
        print(f"{ag:18s} {ip:11s} {rid:6s} {lvl:3d} {(mitre or '-'):18s} {desc[:52]}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Wazuh + GNS3 Ubuntu Desktop Suspicious Activity Simulator")
    ap.add_argument("--ssh-brute", action="store_true", help="Scenario 1: SSH brute force -> ubuntu-desktop-01")
    ap.add_argument("--fim", action="store_true", help="Scenario 2: Real-Time FIM tampering on ubuntu-desktop-01")
    ap.add_argument("--sudo-user", action="store_true", help="Scenario 3: Unauthorized sudo & backdoor user on ubuntu-desktop-02")
    ap.add_argument("--custom-rule", action="store_true", help="Scenario 4: Trigger custom Level 12 & 10 SOC rules on ubuntu-desktop-02")
    ap.add_argument("--query-alerts", action="store_true", help="Query live Wazuh Indexer alerts")
    args = ap.parse_args()
    if args.ssh_brute:
        scenario_ssh_bruteforce()
    elif args.fim:
        scenario_fim_tampering()
    elif args.sudo_user:
        scenario_sudo_and_backdoor_user()
    elif args.custom_rule:
        scenario_custom_rule()
    elif args.query_alerts:
        query_wazuh_alerts()
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
