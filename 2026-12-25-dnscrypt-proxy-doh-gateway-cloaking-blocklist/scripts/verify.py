#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for DNSCrypt-Proxy Zero-Bypass DoH Gateway Lab."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-dnscrypt-proxy-doh-gateway-cloaking-blocklist")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Client", "Edge-FRR-FW", "DMZ-DNSCrypt-Proxy", "Upstream-DoH-DNS")}

    _, ver = dexec(cids["DMZ-DNSCrypt-Proxy"], "/usr/local/bin/dnscrypt-proxy -version")
    lines = [
        "=== DNSCrypt-Proxy Zero-Bypass DoH Gateway, Cloaking & C2 Blocklist — Live Verification ===",
        f"Tool: dnscrypt-proxy v{ver}",
    ]
    passed = 0

    # Start packet-buffered wire PCAP on Edge-FRR-FW eth2 (Upstream DoH link — proves encrypted :443 & 0 UDP/53!)
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/dnscrypt-doh-upstream.pcap && nohup tcpdump -U -i eth2 -w /tmp/dnscrypt-doh-upstream.pcap 'tcp port 443 or port 53' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Edge-FRR-FW drops Corp-Client direct bypass to Upstream-DoH-DNS (:53 & :443)
    _, oob_state = dexec(cids["DMZ-DNSCrypt-Proxy"], "cat /sys/class/net/eth1/operstate")
    rc_b53, _ = dexec(cids["Corp-Client"], "dig +time=2 +tries=1 @10.66.30.10 app.partner.lab")
    rc_b443, _ = dexec(cids["Corp-Client"], "curl -sk --max-time 2 https://10.66.30.10/dns-query")
    _, fw_drop = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '10.66.30.10' | grep DROP")
    fw_hit = any(int(tok) > 0 for tok in fw_drop.split()[:1] if tok.isdigit())
    if oob_state == "down" and rc_b53 != 0 and rc_b443 != 0 and fw_hit:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Edge-FRR-FW drops Corp-Client direct DNS/DoH bypass!")
        lines.append(f"    oob_eth1={oob_state} | bypass_53_rc={rc_b53} | bypass_443_rc={rc_b443} | fw_drop_bypass=HIT")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, b53={rc_b53}, b443={rc_b443}, fw={fw_drop}")

    # CHECK 2: Live RFC 8484 Encrypted DoH resolution via DMZ-DNSCrypt-Proxy
    _, ip_app = dexec(cids["Corp-Client"], "dig +short @172.16.66.10 app.partner.lab")
    _, ip_api = dexec(cids["Corp-Client"], "dig +short @172.16.66.10 api.partner.lab")
    if ip_app.strip() == "10.66.30.50" and ip_api.strip() == "10.66.30.51":
        passed += 1
        lines.append("[CHECK 2/6] PASS — Encrypted RFC 8484 DoH resolved app.partner.lab (.50) & api.partner.lab (.51)!")
    else:
        _, dlog = dexec(cids["DMZ-DNSCrypt-Proxy"], "cat /var/log/dnscrypt-proxy/daemon.log 2>/dev/null || true")
        lines.append(f"[CHECK 2/6] FAIL — app={ip_app}, api={ip_api}, log={dlog[-220:]}")

    # CHECK 3: Local Domain Cloaking (cloaking-rules.txt) serves internal IPs locally
    _, ip_portal = dexec(cids["Corp-Client"], "dig +short @172.16.66.10 portal.corp.lab")
    _, ip_vault = dexec(cids["Corp-Client"], "dig +short @172.16.66.10 vault.corp.lab")
    if ip_portal.strip() == "172.16.66.100" and ip_vault.strip() == "172.16.66.200":
        passed += 1
        lines.append("[CHECK 3/6] PASS — Domain cloaking resolved portal.corp.lab (.100) & vault.corp.lab (.200) locally!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — portal={ip_portal}, vault={ip_vault}")

    # CHECK 4: C2 Threat Blocklist (blocked-names.txt) stops c2.evil.lab & logs exact hit in blocked.log
    _, out_c2 = dexec(cids["Corp-Client"], "dig +short @172.16.66.10 c2.evil.lab")
    _, blog = dexec(cids["DMZ-DNSCrypt-Proxy"], "cat /var/log/dnscrypt-proxy/blocked.log 2>/dev/null || true")
    if "198.51.100.66" not in out_c2 and "c2.evil.lab" in blog and "*.evil.lab" in blog:
        passed += 1
        lines.append("[CHECK 4/6] PASS — Blocklist blocked c2.evil.lab (never returned 198.51.100.66) & logged *.evil.lab hit!")
    else:
        lines.append(f"[CHECK 4/6] FAIL — out_c2={out_c2}, blog={blog}")

    # CHECK 5: Audit query.log captures PASS, CLOAK & BLOCK telemetry cleanly
    _, qlog = dexec(cids["DMZ-DNSCrypt-Proxy"], "cat /var/log/dnscrypt-proxy/query.log 2>/dev/null || true")
    if "app.partner.lab" in qlog and "portal.corp.lab" in qlog and "c2.evil.lab" in qlog:
        passed += 1
        lines.append("[CHECK 5/6] PASS — query.log archived structured DoH PASS, CLOAK & BLOCK audit events!")
    else:
        lines.append(f"[CHECK 5/6] FAIL — qlog={qlog[:200]}")

    # CHECK 6: Wire PCAP on Edge-FRR-FW eth2 proves encrypted TCP/443 DoH with 0 UDP/53 & 0 cleartext domain leak!
    time.sleep(1)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/dnscrypt-doh-upstream.pcap", str(cap_dir / "dnscrypt-doh-upstream.pcap")], check=True)
    (cap_dir / "blocked.log").write_text(blog + "\n")
    (cap_dir / "query.log").write_text(qlog + "\n")

    pcap_bytes = (cap_dir / "dnscrypt-doh-upstream.pcap").stat().st_size
    _, dump_txt = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/dnscrypt-doh-upstream.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p443 = sum(1 for ln in pkt_lines if ".443" in ln)
    p53 = sum(1 for ln in pkt_lines if ".53 " in ln or ".53:" in ln)
    _, ascii_dump = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -A -r /tmp/dnscrypt-doh-upstream.pcap 2>/dev/null || true")
    cleartext_leak = "app.partner.lab" in ascii_dump or "partner" in ascii_dump
    if pcap_bytes > 1500 and p443 > 10 and p53 == 0 and not cleartext_leak:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Upstream eth2 PCAP proves encrypted DoH TCP/443 (0 UDP/53 & 0 cleartext leak)!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | p443={p443} | p53={p53} | cleartext_leak={cleartext_leak}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, p443={p443}, p53={p53}, leak={cleartext_leak}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
