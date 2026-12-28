#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for Paramiko SSHv2 Multi-Router Drift & SFTP Backup Lab."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-paramiko-ssh-router-drift-sftp-backup")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise SystemExit(f"FAIL: project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("NetAuto-Controller", "Mgmt-FRR-FW", "Core-FRR-R1", "Corp-User")}

    _, ver = dexec(cids["NetAuto-Controller"], "python3 -c 'import paramiko; print(paramiko.__version__)'")
    lines = [
        "=== Paramiko SSHv2 Router Drift Audit, Auto-Remediation & SFTP Backup — Live Verification ===",
        f"Tool: paramiko v{ver}",
    ]
    passed = 0

    # Start packet-buffered live wire PCAP on Mgmt-FRR-FW eth1
    dexec(cids["Mgmt-FRR-FW"], "rm -f /tmp/paramiko-ssh.pcap && nohup tcpdump -U -i eth1 -w /tmp/paramiko-ssh.pcap 'tcp port 22' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Mgmt-FRR-FW drops Corp-User SSH :22 to Core-FRR-R1
    _, oob_state = dexec(cids["Core-FRR-R1"], "cat /sys/class/net/eth1/operstate")
    rc_usr, _ = dexec(cids["Corp-User"], "nc -z -w 2 172.16.63.10 22")
    _, fw_drop = dexec(cids["Mgmt-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep 'dpt:22' | grep DROP")
    fw_hit = any(int(tok) > 0 for tok in fw_drop.split()[:1] if tok.isdigit())
    if oob_state == "down" and rc_usr != 0 and fw_hit:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Mgmt-FRR-FW drops Corp-User SSH (:22) to Core-FRR-R1!")
        lines.append(f"    oob_eth1={oob_state} | corp_user_ssh_rc={rc_usr} | fw_drop_ssh=HIT")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, usr_rc={rc_usr}, fw={fw_drop}")

    # CHECK 2: Paramiko RejectPolicy blocks unpinned host key & accepts pinned Ed25519 known_hosts
    rc_rej, out_rej = dexec(cids["NetAuto-Controller"], "python3 /etc/netauto/paramiko_remediate.py test_reject")
    rc_aud0, out_aud0 = dexec(cids["NetAuto-Controller"], "python3 /etc/netauto/paramiko_remediate.py audit")
    j_rej = json.loads(out_rej) if rc_rej == 0 else {}
    j_aud0 = json.loads(out_aud0) if rc_aud0 == 0 else {}
    if j_rej.get("rejected") is True and j_aud0.get("status") == "COMPLIANT" and j_aud0.get("golden_lo") is True:
        passed += 1
        lines.append("[CHECK 2/6] PASS — Paramiko RejectPolicy blocked unpinned host & pinned Ed25519 audit COMPLIANT!")
    else:
        lines.append(f"[CHECK 2/6] FAIL — rej={out_rej}, aud0={out_aud0}")

    # CHECK 3: Inject unauthorized blackhole drift into Core-FRR-R1 -> Paramiko detects DRIFT_DETECTED
    dexec(cids["Core-FRR-R1"], 'vtysh -c "configure terminal" -c "ip route 198.51.100.0/24 blackhole" -c "end"')
    rc_aud1, out_aud1 = dexec(cids["NetAuto-Controller"], "python3 /etc/netauto/paramiko_remediate.py audit")
    j_aud1 = json.loads(out_aud1) if rc_aud1 == 0 else {}
    if j_aud1.get("status") == "DRIFT_DETECTED" and j_aud1.get("rogue_route") is True:
        passed += 1
        lines.append("[CHECK 3/6] PASS — Paramiko detected rogue blackhole route drift (198.51.100.0/24) live!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — aud1={out_aud1}")

    # CHECK 4: Automated Paramiko remediation removes rogue route & restores COMPLIANT state
    rc_rem, out_rem = dexec(cids["NetAuto-Controller"], "python3 /etc/netauto/paramiko_remediate.py remediate")
    rc_aud2, out_aud2 = dexec(cids["NetAuto-Controller"], "python3 /etc/netauto/paramiko_remediate.py audit")
    j_rem = json.loads(out_rem) if rc_rem == 0 else {}
    j_aud2 = json.loads(out_aud2) if rc_aud2 == 0 else {}
    if j_rem.get("remediated") is True and j_aud2.get("status") == "COMPLIANT" and j_aud2.get("rogue_route") is False:
        passed += 1
        lines.append("[CHECK 4/6] PASS — Paramiko auto-remediated rogue route & verified 0-drift COMPLIANT state!")
    else:
        lines.append(f"[CHECK 4/6] FAIL — rem={out_rem}, aud2={out_aud2}")

    # CHECK 5: Paramiko SFTPClient golden config backup with verified SHA-256 checksum match
    rc_sftp, out_sftp = dexec(cids["NetAuto-Controller"], "python3 /etc/netauto/paramiko_remediate.py sftp_backup")
    j_sftp = json.loads(out_sftp) if rc_sftp == 0 else {}
    if j_sftp.get("match") is True and j_sftp.get("bytes", 0) > 50:
        passed += 1
        lines.append("[CHECK 5/6] PASS — Paramiko SFTPClient archived golden FRR config with verified SHA-256 match!")
        lines.append(f"    bytes={j_sftp['bytes']} | sha256={j_sftp['sha256'][:16]}...")
    else:
        lines.append(f"[CHECK 5/6] FAIL — sftp={out_sftp}")

    # CHECK 6: Wire PCAP proves encrypted SSHv2 / SFTP (:22) with 0 cleartext command/config leak
    time.sleep(1)
    dexec(cids["Mgmt-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Mgmt-FRR-FW']}:/tmp/paramiko-ssh.pcap", str(cap_dir / "paramiko-ssh.pcap")], check=True)
    subprocess.run(["docker", "cp", f"{cids['NetAuto-Controller']}:/var/backups/netauto/core-frr-r1-golden.conf", str(cap_dir / "core-frr-r1-golden.conf")], check=True)

    pcap_path = cap_dir / "paramiko-ssh.pcap"
    pcap_bytes = pcap_path.stat().st_size
    _, dump_txt = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/paramiko-ssh.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p22 = sum(1 for ln in pkt_lines if ".22" in ln)
    _, ascii_dump = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -A -r /tmp/paramiko-ssh.pcap 2>/dev/null || true")
    cleartext_leak = "10.255.63.1" in ascii_dump or "blackhole" in ascii_dump
    if pcap_bytes > 2000 and p22 > 30 and not cleartext_leak:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Wire PCAP proves encrypted SSHv2 & SFTP (:22) with 0 cleartext config leak!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | p22={p22} | cleartext_leak={cleartext_leak}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, p22={p22}, leak={cleartext_leak}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
