#!/usr/bin/env python3
"""scripts/verify.py — 6-check automated verification for the Chisel SSH-over-HTTP Reverse Tunnel ACL Lab."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-chisel-ssh-http-reverse-tunnel-acl")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Private-App-Agent", "Edge-FRR-FW", "DMZ-Chisel-Edge", "WAN-Client")}

    _, ver = dexec(cids["DMZ-Chisel-Edge"], "/usr/local/bin/chisel --version")
    _, fp = dexec(cids["Private-App-Agent"], "cat /etc/chisel/server.fp")
    lines = [
        "=== Chisel SSH-over-HTTP Zero-Inbound Reverse Tunnel & Regex ACL — Live Verification ===",
        f"Tool: chisel v{ver}",
    ]
    passed = 0

    # Start packet-buffered live wire PCAP on Edge-FRR-FW eth1
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/chisel-tunnel.pcap && nohup tcpdump -U -i eth1 -w /tmp/chisel-tunnel.pcap 'tcp port 8000 or tcp port 18080' >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # CHECK 1: Air-gap + Edge-FRR-FW blocks WAN->LAN AND WAN->DMZ :8000 control plane
    _, oob_state = dexec(cids["DMZ-Chisel-Edge"], "cat /sys/class/net/eth1/operstate")
    rc_lan, _ = dexec(cids["WAN-Client"], "curl -sS --max-time 2 http://10.62.10.10:8080/")
    rc_ctrl, _ = dexec(cids["WAN-Client"], "curl -sS --max-time 2 http://172.16.62.10:8000/")
    _, fw_drops = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep DROP")
    if oob_state == "down" and rc_lan != 0 and rc_ctrl != 0 and "8000" in fw_drops:
        passed += 1
        lines.append("[CHECK 1/6] PASS — Air-gapped & Edge-FRR-FW drops WAN->LAN & WAN->Chisel :8000 control plane!")
        lines.append(f"    oob_eth1={oob_state} | wan_lan_rc={rc_lan} | wan_8000_rc={rc_ctrl}")
    else:
        lines.append(f"[CHECK 1/6] FAIL — oob={oob_state}, lan_rc={rc_lan}, ctrl_rc={rc_ctrl}")

    # CHECK 2: Authenticated + fingerprint-pinned reverse tunnel exposes 127.0.0.1:8080 on :18080
    rc2, body2 = dexec(cids["WAN-Client"], "curl -sS --max-time 5 http://172.16.62.10:18080/")
    if rc2 == 0 and "CHISEL_LOOPBACK_ONLY_APP_61" in body2:
        passed += 1
        lines.append("[CHECK 2/6] PASS — WAN-Client reached loopback-only app via Chisel SSH/HTTP tunnel (:18080)!")
        lines.append(f"    response={body2}")
    else:
        lines.append(f"[CHECK 2/6] FAIL — rc={rc2}, body={body2}")

    # CHECK 3: Reject invalid credentials AND wrong SSH server fingerprint
    rc_bad_auth, out_bad_auth = dexec(
        cids["Private-App-Agent"],
        f"/usr/local/bin/chisel client --max-retry-count 1 --auth 'agent-app:WRONGPASS' --fingerprint '{fp}' http://172.16.62.10:8000 R:0.0.0.0:18080:127.0.0.1:8080 2>&1",
    )
    rc_bad_fp, out_bad_fp = dexec(
        cids["Private-App-Agent"],
        "/usr/local/bin/chisel client --max-retry-count 1 --auth 'agent-app:ChiselLabSecret61!' --fingerprint '00:11:22:33:44:55:66:77' http://172.16.62.10:8000 R:0.0.0.0:18080:127.0.0.1:8080 2>&1",
    )
    if rc_bad_auth != 0 and rc_bad_fp != 0 and ("unable to authenticate" in out_bad_auth.lower() or "ssh:" in out_bad_auth.lower()) and "fingerprint" in out_bad_fp.lower():
        passed += 1
        lines.append("[CHECK 3/6] PASS — Chisel rejected both bad credentials & spoofed SSH server fingerprint!")
    else:
        lines.append(f"[CHECK 3/6] FAIL — bad_auth={rc_bad_auth}({out_bad_auth[:90]}), bad_fp={rc_bad_fp}({out_bad_fp[:90]})")

    # CHECK 4: users.json regex ACL blocks unauthorized reverse port R:0.0.0.0:2222:127.0.0.1:8080
    rc_acl, out_acl = dexec(
        cids["Private-App-Agent"],
        f"/usr/local/bin/chisel client --max-retry-count 1 --auth 'agent-app:ChiselLabSecret61!' --fingerprint '{fp}' http://172.16.62.10:8000 R:0.0.0.0:2222:127.0.0.1:8080 2>&1",
    )
    if rc_acl != 0 and ("access" in out_acl.lower() or "denied" in out_acl.lower() or "not allowed" in out_acl.lower()):
        passed += 1
        lines.append("[CHECK 4/6] PASS — users.json regex ACL blocked rogue reverse port :2222 cleanly!")
    else:
        lines.append(f"[CHECK 4/6] FAIL — rc_acl={rc_acl}, out={out_acl[:160]}")

    # CHECK 5: Fail-closed teardown & instant recovery
    dexec(cids["Private-App-Agent"], "killall -9 chisel 2>/dev/null || kill -9 $(pidof chisel) 2>/dev/null || true")
    time.sleep(2.5)
    rc_down, _ = dexec(cids["WAN-Client"], "curl -sS --max-time 2 http://172.16.62.10:18080/")
    dexec(
        cids["Private-App-Agent"],
        f"nohup /usr/local/bin/chisel client --auth 'agent-app:ChiselLabSecret61!' --fingerprint '{fp}' "
        "http://172.16.62.10:8000 R:0.0.0.0:18080:127.0.0.1:8080 >/var/log/chisel-client.log 2>&1 </dev/null &",
    )
    time.sleep(2)
    rc_up, body_up = dexec(cids["WAN-Client"], "curl -sS --max-time 5 http://172.16.62.10:18080/")
    if rc_down != 0 and rc_up == 0 and "CHISEL_LOOPBACK_ONLY_APP_61" in body_up:
        passed += 1
        lines.append("[CHECK 5/6] PASS — Fail-closed teardown closed :18080 immediately & restart restored HTTP 200!")
    else:
        lines.append(f"[CHECK 5/6] FAIL — rc_down={rc_down}, rc_up={rc_up}, body_up={body_up}")

    # CHECK 6: Wire PCAP proves encrypted SSH-over-HTTP (:8000) + edge :18080 with 0 cleartext payload leak on :8000
    time.sleep(1)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)

    cap_dir = DEMO_DIR / "captures"
    cap_dir.mkdir(exist_ok=True)
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/chisel-tunnel.pcap", str(cap_dir / "chisel-tunnel.pcap")], check=True)
    _, srv_log = dexec(cids["DMZ-Chisel-Edge"], "cat /var/log/chisel-server.log")
    (cap_dir / "chisel-server.log").write_text(srv_log + "\n")

    pcap_path = cap_dir / "chisel-tunnel.pcap"
    pcap_bytes = pcap_path.stat().st_size
    _, dump_txt = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/chisel-tunnel.pcap 2>/dev/null || true")
    pkt_lines = [ln for ln in dump_txt.splitlines() if ln.strip()]
    p8000 = sum(1 for ln in pkt_lines if ".8000" in ln)
    p18080 = sum(1 for ln in pkt_lines if ".18080" in ln)
    _, p8000_ascii = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -A -r /tmp/chisel-tunnel.pcap 'tcp port 8000' 2>/dev/null || true")
    cleartext_on_8000 = "CHISEL_LOOPBACK_ONLY_APP_61" in p8000_ascii
    if pcap_bytes > 1000 and p8000 > 0 and p18080 > 0 and not cleartext_on_8000:
        passed += 1
        lines.append("[CHECK 6/6] PASS — Wire PCAP proves encrypted SSH-over-HTTP :8000 (0 cleartext leak) & :18080!")
        lines.append(f"    pcap_bytes={pcap_bytes} | total_pkts={len(pkt_lines)} | p8000={p8000} | p18080={p18080} | cleartext_on_8000={cleartext_on_8000}")
    else:
        lines.append(f"[CHECK 6/6] FAIL — bytes={pcap_bytes}, p8000={p8000}, p18080={p18080}, leak={cleartext_on_8000}")

    lines.append("")
    lines.append(f"RESULT: {passed}/6 CHECKS PASSED")
    out = "\n".join(lines) + "\n"
    (cap_dir / "verify-output.txt").write_text(out)
    print(out, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
