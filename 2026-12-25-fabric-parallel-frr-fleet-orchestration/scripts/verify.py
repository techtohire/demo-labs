#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for Fabric Parallel Multi-Router FRR Fleet Orchestration."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-fabric-parallel-frr-fleet-orchestration")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("NetAuto-Fabric", "Mgmt-FRR-FW", "Core-FRR-R1", "Core-FRR-R2", "Corp-User")}

    _, ver = dexec(cids["NetAuto-Fabric"], "python3 -c 'import fabric; print(fabric.__version__)'")
    lines = [
        "=== Fabric Parallel Multi-Router FRR Fleet Orchestration & Archive — Live Verification ===",
        f"Tool: fabric v{ver}",
    ]
    passed = 0

    # Start packet-buffered wire PCAP on Mgmt-FRR-FW eth1 (captures parallel SSHv2 to BOTH .11 & .12!)
    dexec(cids["Mgmt-FRR-FW"], "rm -f /tmp/fabric-fleet.pcap && nohup tcpdump -U -i eth1 -w /tmp/fabric-fleet.pcap 'tcp port 22' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Mgmt-FRR-FW blocks Corp-User from BOTH Core-FRR-R1 (.11) & Core-FRR-R2 (.12) :22
    _, oob_state = dexec(cids["NetAuto-Fabric"], "cat /sys/class/net/eth1/operstate")
    rc_u1, _ = dexec(cids["Corp-User"], "nc -z -w 2 172.16.67.11 22")
    rc_u2, _ = dexec(cids["Corp-User"], "nc -z -w 2 172.16.67.12 22")
    _, fw_drop = dexec(cids["Mgmt-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep 'dpt:22' | grep DROP")
    fw_hit = any(int(tok) > 0 for tok in fw_drop.split()[:1] if tok.isdigit())
    if oob_state == "down" and rc_u1 != 0 and rc_u2 != 0 and fw_hit:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Mgmt-FRR-FW drops Corp-User SSH (:22) to BOTH R1 & R2!")
        lines.append(f"    oob_eth1={oob_state} | r1_rc={rc_u1} | r2_rc={rc_u2} | fw_drop_fleet=HIT")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, u1={rc_u1}, u2={rc_u2}, fw={fw_drop}")

    # CHECK 2: Fabric ThreadingGroup parallel baseline audit verifies BOTH Core-FRR-R1 & Core-FRR-R2 COMPLIANT
    rc_a0, out_a0 = dexec(cids["NetAuto-Fabric"], "python3 /etc/netauto/fabric_fleet.py audit")
    j_a0 = json.loads(out_a0) if rc_a0 == 0 else {}
    if (
        j_a0.get("Core-FRR-R1", {}).get("status") == "COMPLIANT"
        and j_a0.get("Core-FRR-R1", {}).get("golden_lo") is True
        and j_a0.get("Core-FRR-R2", {}).get("status") == "COMPLIANT"
        and j_a0.get("Core-FRR-R2", {}).get("golden_lo") is True
    ):
        passed += 1
        lines.append("[CHECK 2/6] PASS — Fabric ThreadingGroup audited BOTH Core-FRR-R1 & R2 COMPLIANT in parallel!")
    else:
        lines.append(f"[CHECK 2/6] FAIL — a0={out_a0}")

    # CHECK 3: Inject rogue route 203.0.113.0/24 blackhole on BOTH routers -> parallel audit flags 2/2 DRIFT
    for rname in ("Core-FRR-R1", "Core-FRR-R2"):
        dexec(cids[rname], 'vtysh -c "configure terminal" -c "ip route 203.0.113.0/24 blackhole" -c "end"')
    rc_a1, out_a1 = dexec(cids["NetAuto-Fabric"], "python3 /etc/netauto/fabric_fleet.py audit")
    j_a1 = json.loads(out_a1) if rc_a1 == 0 else {}
    if j_a1.get("Core-FRR-R1", {}).get("status") == "DRIFT" and j_a1.get("Core-FRR-R2", {}).get("status") == "DRIFT":
        passed += 1
        lines.append("[CHECK 3/6] PASS — Fabric ThreadingGroup caught simultaneous 203.0.113.0/24 drift on 2/2 routers!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — a1={out_a1}")

    # CHECK 4: Fabric parallel remediation clears rogue route on BOTH routers & verifies 2/2 COMPLIANT
    rc_rem, out_rem = dexec(cids["NetAuto-Fabric"], "python3 /etc/netauto/fabric_fleet.py remediate")
    rc_a2, out_a2 = dexec(cids["NetAuto-Fabric"], "python3 /etc/netauto/fabric_fleet.py audit")
    j_rem = json.loads(out_rem) if rc_rem == 0 else {}
    j_a2 = json.loads(out_a2) if rc_a2 == 0 else {}
    if j_rem.get("remediated") is True and j_a2.get("Core-FRR-R1", {}).get("status") == "COMPLIANT" and j_a2.get("Core-FRR-R2", {}).get("status") == "COMPLIANT":
        passed += 1
        lines.append("[CHECK 4/6] PASS — Fabric auto-remediated BOTH Core-FRR-R1 & R2 concurrently -> 2/2 COMPLIANT!")
    else:
        lines.append(f"[CHECK 4/6] FAIL — rem={out_rem}, a2={out_a2}")

    # CHECK 5: Fabric parallel SFTP conn.get() archives golden configs for BOTH routers with SHA-256 match!
    rc_arc, out_arc = dexec(cids["NetAuto-Fabric"], "python3 /etc/netauto/fabric_fleet.py archive")
    j_arc = json.loads(out_arc) if rc_arc == 0 else {}
    if j_arc.get("all_matched") is True and len(j_arc.get("backups", {})) == 2:
        passed += 1
        lines.append("[CHECK 5/6] PASS — Fabric conn.get() archived R1 & R2 golden configs with 2/2 SHA-256 matches!")
        lines.append(f"    backups={json.dumps(j_arc['backups'])}")
    else:
        lines.append(f"[CHECK 5/6] FAIL — arc={out_arc}")

    # CHECK 6: Wire PCAP proves parallel encrypted SSHv2 traffic to BOTH .11 & .12 with 0 cleartext leak
    time.sleep(1)
    dexec(cids["Mgmt-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Mgmt-FRR-FW']}:/tmp/fabric-fleet.pcap", str(cap_dir / "fabric-fleet.pcap")], check=True)
    subprocess.run(["docker", "cp", f"{cids['NetAuto-Fabric']}:/var/backups/fabric-fleet/core-frr-r1.conf", str(cap_dir / "core-frr-r1.conf")], check=True)
    subprocess.run(["docker", "cp", f"{cids['NetAuto-Fabric']}:/var/backups/fabric-fleet/core-frr-r2.conf", str(cap_dir / "core-frr-r2.conf")], check=True)

    pcap_bytes = (cap_dir / "fabric-fleet.pcap").stat().st_size
    _, dump_txt = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/fabric-fleet.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p_r1 = sum(1 for ln in pkt_lines if "172.16.67.11" in ln)
    p_r2 = sum(1 for ln in pkt_lines if "172.16.67.12" in ln)
    _, ascii_dump = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -A -r /tmp/fabric-fleet.pcap 2>/dev/null || true")
    cleartext_leak = "203.0.113.0" in ascii_dump or "10.255.67.1" in ascii_dump
    if pcap_bytes > 5000 and p_r1 > 40 and p_r2 > 40 and not cleartext_leak:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Wire PCAP proves parallel encrypted SSHv2 to BOTH R1 & R2 (0 cleartext leak)!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | r1_pkts={p_r1} | r2_pkts={p_r2} | cleartext_leak={cleartext_leak}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, r1={p_r1}, r2={p_r2}, leak={cleartext_leak}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
