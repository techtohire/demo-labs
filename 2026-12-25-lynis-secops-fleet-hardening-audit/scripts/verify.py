#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for the Lynis SecOps Fleet Hardening & Score-Delta Lab."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-lynis-secops-fleet-hardening-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def run_lynis_and_upload(cid: str, phase: str) -> dict:
    dexec(cid, "rm -f /var/log/lynis-report.dat /var/log/lynis.log")
    dexec(cid, "cd /opt/lynis && ./lynis audit system --quick --no-colors --tests-from-group 'banners authentication ssh' >/dev/null 2>&1 || true")
    _, dat = dexec(cid, "cat /var/log/lynis-report.dat 2>/dev/null || true")
    score = 0
    sugs = []
    for ln in dat.splitlines():
        if ln.startswith("hardening_index="):
            score = int(ln.split("=", 1)[1].strip())
        elif ln.startswith("suggestion[]="):
            sugs.append(ln.split("=", 1)[1].strip())
    payload = {
        "host": "DMZ-App-Host",
        "phase": phase,
        "hardening_index": score,
        "suggestion_count": len(sugs),
        "sample_suggestions": sugs[:6],
    }
    dexec(
        cid,
        f"curl -sS -X POST -H 'Content-Type: application/json' -d {json.dumps(json.dumps(payload))} http://10.65.10.10:8080/ingest",
    )
    return payload


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise SystemExit(f"FAIL: project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("SOC-Compliance-Hub", "Edge-FRR-FW", "DMZ-App-Host", "WAN-Attacker")}

    _, ver = dexec(cids["DMZ-App-Host"], "cd /opt/lynis && ./lynis show version")
    lines = [
        "=== Lynis SecOps Fleet Hardening Audit & Score-Delta Telemetry — Live Verification ===",
        f"Tool: Lynis v{ver}",
    ]
    passed = 0

    # Reset compliance hub state & Phase 1 baseline
    dexec(cids["SOC-Compliance-Hub"], "curl -sS -X POST http://127.0.0.1:8080/reset >/dev/null 2>&1 || (nohup python3 /etc/compliance_hub.py >/tmp/hub.log 2>&1 </dev/null &)")
    dexec(
        cids["DMZ-App-Host"],
        "cp /etc/ssh/sshd-baseline.conf /etc/ssh/sshd_config && chmod 644 /etc/ssh/sshd_config && "
        "rm -f /etc/issue /etc/issue.net /etc/profile.d/secops-umask.sh && "
        "sed -i 's/umask 027/umask 022/g' /etc/profile && "
        "(killall sshd 2>/dev/null || true) && /usr/sbin/sshd",
    )
    time.sleep(1)

    # Start packet-buffered wire PCAP on Edge-FRR-FW eth0 (SOC Compliance Hub link)
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/lynis-compliance.pcap && nohup tcpdump -U -i eth0 -w /tmp/lynis-compliance.pcap 'tcp port 8080' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Edge-FRR-FW blocks WAN-Attacker forging reports on SOC-Compliance-Hub :8080
    _, oob_state = dexec(cids["DMZ-App-Host"], "cat /sys/class/net/eth1/operstate")
    rc_wan, _ = dexec(
        cids["WAN-Attacker"],
        "curl -sS --max-time 2 -X POST http://10.65.10.10:8080/ingest -d '{\"phase\":\"forged\",\"hardening_index\":100}'",
    )
    _, fw_drop = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep 'dpt:8080' | grep DROP")
    fw_hit = any(int(tok) > 0 for tok in fw_drop.split()[:1] if tok.isdigit())
    if oob_state == "down" and rc_wan != 0 and fw_hit:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Edge-FRR-FW drops WAN-Attacker forged report to SOC :8080!")
        lines.append(f"    oob_eth1={oob_state} | wan_spoof_rc={rc_wan} | fw_drop_8080=HIT")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, wan_rc={rc_wan}, fw={fw_drop}")

    # CHECK 2: Phase 1 Lynis baseline audit flags weak SSH & missing legal banners
    p1 = run_lynis_and_upload(cids["DMZ-App-Host"], "phase1-baseline")
    if p1["suggestion_count"] >= 4:
        passed += 1
        lines.append(f"[CHECK 2/6] PASS — Phase 1 Lynis caught {p1['suggestion_count']} SSH/banner suggestions (hardening_index={p1['hardening_index']})!")
    else:
        lines.append(f"[CHECK 2/6] FAIL — p1={p1}")

    # CHECK 3: Verify Phase 1 telemetry landed in SOC-Compliance-Hub with 0 forged reports
    _, rep1_raw = dexec(cids["SOC-Compliance-Hub"], "curl -sS http://127.0.0.1:8080/reports")
    rep1 = json.loads(rep1_raw)
    if rep1["count"] == 1 and rep1["reports"][0]["phase"] == "phase1-baseline" and "forged" not in rep1_raw:
        passed += 1
        lines.append("[CHECK 3/6] PASS — SOC-Compliance-Hub stored Phase 1 Lynis telemetry cleanly (0 forged WAN reports)!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — rep1={rep1_raw[:180]}")

    # CHECK 4: Apply Phase 2 CIS SSH + legal banner + umask 027 remediation & re-run Lynis -> score jumps & suggestions drop!
    banner_txt = "Authorized access only. All activity is monitored and logged for SecOps compliance."
    dexec(
        cids["DMZ-App-Host"],
        f"cp /etc/ssh/sshd-hardened.conf /etc/ssh/sshd_config && chmod 600 /etc/ssh/sshd_config && "
        f"printf '%s\\n' '{banner_txt}' > /etc/issue && printf '%s\\n' '{banner_txt}' > /etc/issue.net && "
        "sed -i 's/umask 022/umask 027/g' /etc/profile && "
        "mkdir -p /etc/profile.d && printf 'umask 027\\n' > /etc/profile.d/secops-umask.sh && "
        "(killall sshd 2>/dev/null || true) && /usr/sbin/sshd",
    )
    p2 = run_lynis_and_upload(cids["DMZ-App-Host"], "phase2-hardened")
    if p2["hardening_index"] > p1["hardening_index"] and p2["suggestion_count"] < p1["suggestion_count"]:
        passed += 1
        lines.append(
            f"[CHECK 4/6] PASS — Phase 2 CIS hardening raised Lynis score ({p1['hardening_index']} -> {p2['hardening_index']}) "
            f"& cut suggestions ({p1['suggestion_count']} -> {p2['suggestion_count']})!"
        )
    else:
        lines.append(f"[CHECK 4/6] FAIL — p1={p1}, p2={p2}")

    # CHECK 5: SOC-Compliance-Hub tracks full Phase 1 -> Phase 2 delta cleanly
    _, rep2_raw = dexec(cids["SOC-Compliance-Hub"], "curl -sS http://127.0.0.1:8080/reports")
    rep2 = json.loads(rep2_raw)
    if rep2["count"] == 2 and rep2["reports"][1]["hardening_index"] > rep2["reports"][0]["hardening_index"]:
        passed += 1
        delta = rep2["reports"][1]["hardening_index"] - rep2["reports"][0]["hardening_index"]
        lines.append(f"[CHECK 5/6] PASS — SOC-Compliance-Hub verified +{delta} hardening_index delta across 2 live uploads!")
    else:
        lines.append(f"[CHECK 5/6] FAIL — rep2={rep2_raw[:180]}")

    # CHECK 6: Wire PCAP captures both DMZ->SOC compliance uploads on TCP/8080
    time.sleep(1)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/lynis-compliance.pcap", str(cap_dir / "lynis-compliance.pcap")], check=True)
    (cap_dir / "soc-compliance-reports.json").write_text(rep2_raw + "\n")

    pcap_bytes = (cap_dir / "lynis-compliance.pcap").stat().st_size
    _, dump_txt = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/lynis-compliance.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p8080 = sum(1 for ln in pkt_lines if ".8080" in ln)
    if pcap_bytes > 1000 and p8080 >= 12:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Wire PCAP captures Phase 1 & Phase 2 Lynis compliance uploads on TCP/8080!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | p8080={p8080}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, p8080={p8080}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
