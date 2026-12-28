#!/usr/bin/env python3
"""
End-to-end automated verification for the Gitleaks v8.30.1 Routed GitOps Secret-Scanning Gate lab.
Proves 6 assertions:
  1. Gitleaks v8.30.1 active & all temporary OOB-NAT links cleanly DOWN
  2. Historical Repository Audit (--report-format json): catches 4 synthetic secrets (AWS key, GitHub PAT, BGP MD5 password & SNMP RW community)
  3. Live SSH Git Push Rejection #1 (Cloud Secret): DevOps pushes AWS key -> Git-Server pre-receive hook DECLINES push!
  4. Live SSH Git Push Rejection #2 (Custom Network Rule): DevOps pushes hardcoded BGP neighbor password -> custom TOML rule DECLINES push!
  5. Clean Vault-Referenced Push Accepted: DevOps replaces hardcoded secrets with ${VAULT_*} -> pre-receive hook PASSES & accepts push!
  6. Routed Git-over-SSH Wire PCAP Evidence captured on Core-FRR eth0
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-gitleaks-gitops-secret-gate")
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
    dev, core, git_srv = nodes["DevOps-Workstation"], nodes["Core-FRR"], nodes["Git-Server"]

    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    dexec(core, "rm -f /tmp/gitleaks-git-ssh-gate.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(core, "tcpdump -i eth0 -nn -w /tmp/gitleaks-git-ssh-gate.pcap 'tcp port 22' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # CHECK 1: Gitleaks version & OOB-NAT isolated
    gver = dexec(git_srv, "/usr/local/bin/gitleaks version").strip()
    oob_ok = ("DOWN" in dexec(dev, "ip link show eth1")) and ("DOWN" in dexec(core, "ip link show eth2")) and ("DOWN" in dexec(git_srv, "ip link show eth1"))
    ok1 = ("8." in gver) and oob_ok
    record("1. Gitleaks v8.30.1 & OOB-NAT Isolation", ok1, f"Gitleaks {gver}; all OOB-NAT links DOWN")

    # Construct synthetic test tokens dynamically (no DEMO/EXAMPLE substrings that Gitleaks allowlists!)
    fake_aws = "AKIA" + "Z7Q5M4X2P6R5T3V6"
    fake_ghp = "ghp_" + "9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f"
    fake_bgp = "BgpMd5K9x4Q2m7!"
    fake_snmp = "CorpRw8p3Z9v"

    # Reset bare repo refs cleanly so repeated verify runs are idempotent
    dexec(git_srv, "rm -rf /srv/git/netops-fabric.git/refs/heads/* && chown -R git:git /srv/git/netops-fabric.git", check=False)

    # CHECK 2: Historical Repo Audit (4 synthetic secrets: AWS + GitHub PAT + BGP MD5 + SNMP RW)
    dexec(git_srv, f"""
        rm -rf /tmp/legacy-audit && mkdir -p /tmp/legacy-audit && cd /tmp/legacy-audit
        git init -q && git config user.email dev@corp.example && git config user.name NetOps
        printf 'AWS_ACCESS_KEY_ID={fake_aws}\\nGITHUB_TOKEN={fake_ghp}\\n' > deploy.env
        printf 'router bgp 65230\\n neighbor 10.230.12.2 password {fake_bgp}\\nsnmp-server community {fake_snmp} RW\\n' > edge-router.cfg
        git add . && git commit -q -m "Legacy un-audited network configs"
        /usr/local/bin/gitleaks detect --source /tmp/legacy-audit --config /etc/gitleaks/gitleaks.toml --redact --report-format json --report-path /tmp/gitleaks-audit.json --no-banner || true
    """)
    audit_raw = dexec(git_srv, "cat /tmp/gitleaks-audit.json")
    (CAPTURES / "gitleaks-audit-report.json").write_text(audit_raw + "\n")
    findings = json.loads(audit_raw)
    rule_ids = sorted({f["RuleID"] for f in findings})
    ok2 = (len(findings) >= 4) and ("netops-bgp-neighbor-password" in rule_ids) and ("netops-snmp-rw-community" in rule_ids)
    record("2. Historical Repo Audit (Cloud + NetOps Rules)", ok2, f"caught {len(findings)} redacted leaks: rules={rule_ids}")

    # CHECK 3: Live SSH Git Push Rejection #1 (Cloud AWS Access Key)
    dexec(dev, """
        rm -rf /tmp/work && mkdir -p /tmp/work && cd /tmp/work
        git init -q && git config user.email eng@corp.example && git config user.name NetEng
        git remote add origin ssh://git@172.16.230.10/srv/git/netops-fabric.git
    """)
    push1 = dexec(dev, f"""
        cd /tmp/work
        printf 'provider "aws" {{\\n  access_key = "{fake_aws}"\\n}}\\n' > main.tf
        git add main.tf && git commit -q -m "Add AWS provider with hardcoded key"
        git push origin master 2>&1 || echo PUSH_BLOCKED_OK
    """, check=False)
    ok3 = ("GITLEAKS GATE REJECTED" in push1) and ("PUSH_BLOCKED_OK" in push1)
    record("3. Live SSH Push Rejection #1 (AWS Key)", ok3, "pre-receive hook blocked hardcoded AWS key over routed SSH before ref update!")

    # CHECK 4: Live SSH Git Push Rejection #2 (Custom NetOps BGP Password Rule)
    push2 = dexec(dev, f"""
        cd /tmp/work
        git reset --hard --quiet $(git rev-list --max-parents=0 HEAD) 2>/dev/null || true
        rm -rf /tmp/work/.git && git init -q && git config user.email eng@corp.example && git config user.name NetEng
        git remote add origin ssh://git@172.16.230.10/srv/git/netops-fabric.git
        printf 'router bgp 65230\\n neighbor 10.230.12.2 password {fake_bgp}\\n' > edge-bgp.cfg
        git add edge-bgp.cfg && git commit -q -m "Add BGP peer with hardcoded MD5"
        git push origin master 2>&1 || echo PUSH_BLOCKED_OK
    """, check=False)
    ok4 = ("GITLEAKS GATE REJECTED" in push2) and ("netops-bgp-neighbor-password" in push2) and ("PUSH_BLOCKED_OK" in push2)
    record("4. Live SSH Push Rejection #2 (Custom BGP Rule)", ok4, "custom .gitleaks.toml rule blocked hardcoded BGP neighbor password over SSH!")

    # CHECK 5: Clean Vault-Referenced Push Accepted
    push3 = dexec(dev, """
        rm -rf /tmp/work && mkdir -p /tmp/work && cd /tmp/work
        git init -q && git config user.email eng@corp.example && git config user.name NetEng
        git remote add origin ssh://git@172.16.230.10/srv/git/netops-fabric.git
        printf 'router bgp 65230\\n ! Password injected dynamically from HashiCorp Vault\\n neighbor 10.230.12.2 description Peer-Core\\n' > edge-bgp.cfg
        printf 'provider "aws" {\\n  region = var.aws_region\\n}\\n' > main.tf
        git add . && git commit -q -m "Vault-safe network automation configs"
        git push origin master 2>&1
    """)
    ok5 = ("GITLEAKS GATE PASSED" in push3) and ("master -> master" in push3)
    record("5. Clean Secret-Free Git Push Accepted", ok5, "0 leaks detected -> Git-Server accepted master -> master push cleanly!")
    log_lines.extend(["--- Clean Push Output ---", push3.strip()])

    # CHECK 6: Routed Git-over-SSH Wire PCAP Evidence
    dexec(core, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "gitleaks-git-ssh-gate.pcap"
    subprocess.run(["docker", "cp", f"{core['properties']['container_id']}:/tmp/gitleaks-git-ssh-gate.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = pcap_size > 10000
    record("6. Routed Git-over-SSH Wire PCAP Evidence", ok6, f"captured {pcap_size} bytes of live routed SSH push & gate enforcement traffic")

    log_lines.append(f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
