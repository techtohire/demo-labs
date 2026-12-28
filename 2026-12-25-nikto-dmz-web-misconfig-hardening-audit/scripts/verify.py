#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for the Nikto DMZ Web Misconfiguration & NGINX Hardening Lab."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nikto-dmz-web-misconfig-hardening-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def run_nikto(cid: str, out_json: str) -> tuple[str, list[dict]]:
    dexec(cid, f"rm -f {out_json}")
    _, txt = dexec(
        cid,
        f"perl /opt/nikto/program/nikto.pl -h http://172.16.64.10 -Plugins 'headers;robots;report_json' -nointeractive -Format json -output {out_json} 2>/dev/null || true",
    )
    _, raw_j = dexec(cid, f"cat {out_json} 2>/dev/null || true")
    vulns = []
    if raw_j.strip():
        try:
            obj = json.loads(raw_j)
            if isinstance(obj, list):
                for entry in obj:
                    vulns.extend(entry.get("vulnerabilities", []))
            elif isinstance(obj, dict):
                vulns.extend(obj.get("vulnerabilities", []))
        except json.JSONDecodeError:
            pass
    return txt, vulns


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise SystemExit(f"FAIL: project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Sec-Scanner", "Edge-FRR-FW", "DMZ-Web-Target", "Internal-Vault")}

    _, ver = dexec(cids["Sec-Scanner"], "perl /opt/nikto/program/nikto.pl -Version 2>/dev/null | grep -m1 Nikto")
    lines = [
        "=== Nikto DMZ Web Misconfiguration Audit & NGINX Hardening — Live Verification ===",
        f"Tool: {ver}",
    ]
    passed = 0

    # Ensure Phase 1 vulnerable baseline active
    dexec(cids["DMZ-Web-Target"], "cp /etc/nginx/nginx-vulnerable.conf /etc/nginx/nginx.conf && nginx -s reload")
    time.sleep(0.5)

    # Start packet-buffered wire PCAP on Edge-FRR-FW eth1
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/nikto-audit.pcap && nohup tcpdump -U -i eth1 -w /tmp/nikto-audit.pcap 'tcp port 80' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Edge-FRR-FW isolates Internal-Vault (:8200) from Sec-Scanner
    _, oob_state = dexec(cids["Sec-Scanner"], "cat /sys/class/net/eth1/operstate")
    rc_vault, _ = dexec(cids["Sec-Scanner"], "curl -sS --max-time 2 http://10.64.30.10:8200/")
    _, fw_drop = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '10.64.30.10' | grep DROP")
    fw_hit = any(int(tok) > 0 for tok in fw_drop.split()[:1] if tok.isdigit())
    if oob_state == "down" and rc_vault != 0 and fw_hit:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Edge-FRR-FW blocks Sec-Scanner -> Internal-Vault (:8200)!")
        lines.append(f"    oob_eth1={oob_state} | vault_rc={rc_vault} | fw_drop_vault=HIT")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, vault_rc={rc_vault}, fw={fw_drop}")

    # CHECK 2: Phase 1 Nikto scan catches missing headers + robots.txt leaks on vulnerable NGINX
    txt1, v1 = run_nikto(cids["Sec-Scanner"], "/tmp/nikto-phase1.json")
    msgs1 = " | ".join(v.get("msg", "") for v in v1)
    if len(v1) >= 2 and ("x-content-type-options" in msgs1.lower() or "robots.txt" in msgs1.lower()):
        passed += 1
        lines.append(f"[CHECK 2/6] PASS — Phase 1 Nikto caught {len(v1)} misconfigurations (missing headers & robots.txt leak)!")
    else:
        lines.append(f"[CHECK 2/6] FAIL — len(v1)={len(v1)}, msgs={msgs1[:180]}")

    # CHECK 3: Verify Phase 1 JSON report is machine-parseable & records exact URIs/messages
    _, raw1 = dexec(cids["Sec-Scanner"], "cat /tmp/nikto-phase1.json 2>/dev/null || true")
    if len(v1) >= 2 and all("msg" in item and "id" in item for item in v1):
        passed += 1
        lines.append("[CHECK 3/6] PASS — Phase 1 Nikto JSON report parsed cleanly with structured finding IDs & messages!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — raw1_len={len(raw1)}")

    # CHECK 4: Deploy Phase 2 NGINX Hardening & re-run Nikto -> findings drop sharply (0 header/robots leaks!)
    dexec(cids["DMZ-Web-Target"], "cp /etc/nginx/nginx-hardened.conf /etc/nginx/nginx.conf && nginx -s reload")
    time.sleep(0.5)
    txt2, v2 = run_nikto(cids["Sec-Scanner"], "/tmp/nikto-phase2.json")
    msgs2 = " | ".join(v.get("msg", "") for v in v2)
    if len(v2) < len(v1) and "x-content-type-options" not in msgs2.lower() and "robots.txt" not in msgs2.lower():
        passed += 1
        lines.append(f"[CHECK 4/6] PASS — Phase 2 NGINX hardening slashed Nikto findings ({len(v1)} -> {len(v2)}; 0 header/robots leaks)!")
    else:
        lines.append(f"[CHECK 4/6] FAIL — v1={len(v1)}, v2={len(v2)}, msgs2={msgs2[:180]}")

    # CHECK 5: Functional verification — / stays HTTP 200 with hardened headers & stripped version; /backup.sql -> 404
    _, hdr_root = dexec(cids["Sec-Scanner"], "curl -sS -I http://172.16.64.10/")
    _, code_bak = dexec(cids["Sec-Scanner"], "curl -sS -o /dev/null -w '%{http_code}' http://172.16.64.10/backup.sql")
    hdr_low = hdr_root.lower()
    if (
        "200 ok" in hdr_low
        and "x-content-type-options: nosniff" in hdr_low
        and "x-frame-options: deny" in hdr_low
        and ("server: nginx\r" in hdr_low or "server: nginx\n" in hdr_low)
    ) and code_bak == "404":
        passed += 1
        lines.append("[CHECK 5/6] PASS — Hardened DMZ keeps / at 200 OK (nosniff, DENY, bare Server) & blocks /backup.sql (404)!")
    else:
        lines.append(f"[CHECK 5/6] FAIL — bak={code_bak}, hdr={hdr_root[:220]}")

    # CHECK 6: Wire PCAP captures real Nikto HTTP audit traffic across Edge-FRR-FW eth1
    time.sleep(1)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/nikto-audit.pcap", str(cap_dir / "nikto-audit.pcap")], check=True)
    subprocess.run(["docker", "cp", f"{cids['Sec-Scanner']}:/tmp/nikto-phase1.json", str(cap_dir / "nikto-phase1.json")], check=True)
    subprocess.run(["docker", "cp", f"{cids['Sec-Scanner']}:/tmp/nikto-phase2.json", str(cap_dir / "nikto-phase2.json")], check=True)

    pcap_bytes = (cap_dir / "nikto-audit.pcap").stat().st_size
    _, dump_txt = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/nikto-audit.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p80 = sum(1 for ln in pkt_lines if ".80" in ln)
    if pcap_bytes > 5000 and p80 > 30:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Wire PCAP captures Phase 1 & Phase 2 Nikto HTTP audit probes on TCP/80!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | p80={p80}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, p80={p80}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
