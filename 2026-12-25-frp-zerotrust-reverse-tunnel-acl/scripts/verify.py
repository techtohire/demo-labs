#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for FRP Zero-Inbound Reverse Tunnel & allowPorts Security Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-frp-zerotrust-reverse-tunnel-acl")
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
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    priv, fw, edge, wan = cids["Private-App-Host"], cids["Edge-FRR-FW"], cids["DMZ-FRP-Edge"], cids["WAN-User"]

    ver = dexec(edge, "/usr/local/bin/frps --version 2>&1 | head -n 1")
    print("=== FRP Zero-Inbound Reverse Tunnel, TLS Auth & allowPorts ACL — Live Verification ===")
    print(f"Tool: frps/frpc v{ver}")

    passed = 0
    summary = {"version": ver}

    # Ensure frpc is running cleanly before PCAP
    if not dexec(priv, "pidof frpc"):
        dexec(priv, "nohup /usr/local/bin/frpc -c /etc/frp/frpc.toml >/dev/null 2>&1 &")
        time.sleep(2)

    # Start live wire PCAP on Edge-FRR-FW eth1 (captures TLS :7000 tunnel + :18080 WAN ingress!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/frp-tunnel.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/frp-tunnel.pcap 'tcp and (port 7000 or port 18080)' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & BOTH direct WAN->PrivateLAN AND WAN->frps(:7000) DROPPED by Edge-FRR-FW!
    oob_priv = dexec(priv, "ip -br link show eth1")
    oob_edge = dexec(edge, "ip -br link show eth1")
    direct_lan = dexec(wan, "curl -sf --max-time 2 http://10.58.10.10:8080/ >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    wan_ctrl = dexec(wan, "curl -sf --max-time 2 http://172.16.58.10:7000/ >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_lan = any("10.58.10.0/24" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    drop_7000 = any("dpt:7000" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_priv and "DOWN" in oob_edge and direct_lan == "BLOCKED" and wan_ctrl == "BLOCKED" and drop_lan and drop_7000)
    summary["check1"] = {"oob_down": ("DOWN" in oob_priv and "DOWN" in oob_edge), "direct_lan": direct_lan, "wan_ctrl_7000": wan_ctrl, "fw_drops": (drop_lan and drop_7000)}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped & Edge-FRR-FW drops direct WAN->LAN & WAN->frps(:7000)!")
    print(f"    OOB-priv={oob_priv} | direct_lan={direct_lan} | wan_7000={wan_ctrl} | fw_drops={drop_lan and drop_7000}")
    if c1:
        passed += 1

    # CHECK 2: WAN-User reaches Private-App-Host (bound strictly to 127.0.0.1:8080!) via FRP Edge :18080!
    resp = dexec(wan, "curl -sS --max-time 4 http://172.16.58.10:18080/api/status")
    (CAP_DIR / "frp-tunneled-response.json").write_text(resp + "\n")
    c2 = ("FRP_TUNNELED_INTERNAL_APP_57" in resp and '"inbound_fw_ports_required": 0' in resp)
    summary["check2"] = {"tunneled_app_delivered": c2}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — WAN-User reached private 127.0.0.1:8080 app via FRP TLS tunnel (:18080)!")
    print(f"    response={resp}")
    if c2:
        passed += 1

    # CHECK 3: Rogue invalid-token frpc client is immediately REJECTED by frps!
    rogue_tok = dexec(
        priv,
        "printf 'serverAddr = \"172.16.58.10\"\\nserverPort = 7000\\nauth.method = \"token\"\\nauth.token = \"wrong-token\"\\ntransport.tls.enable = true\\n' > /tmp/bad-tok.toml && "
        "timeout 4 /usr/local/bin/frpc -c /tmp/bad-tok.toml 2>&1 || true",
    )
    (CAP_DIR / "rogue-token-rejected.log").write_text(rogue_tok + "\n")
    c3 = ("token" in rogue_tok.lower() and ("match" in rogue_tok.lower() or "error" in rogue_tok.lower() or "failed" in rogue_tok.lower()))
    summary["check3"] = {"rogue_token_rejected": c3}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — frps rejected unauthorized bad-token frpc login cleanly!")
    if c3:
        passed += 1

    # CHECK 4: allowPorts guardrail rejects authenticated frpc attempting to publish unauthorized port 2222!
    rogue_port = dexec(
        priv,
        "printf 'serverAddr = \"172.16.58.10\"\\nserverPort = 7000\\nauth.method = \"token\"\\nauth.token = \"lab-frp-token-57\"\\ntransport.tls.enable = true\\nloginFailExit = true\\n[[proxies]]\\nname = \"rogue-ssh\"\\ntype = \"tcp\"\\nlocalIP = \"127.0.0.1\"\\nlocalPort = 8080\\nremotePort = 2222\\n' > /tmp/bad-port.toml && "
        "timeout 4 /usr/local/bin/frpc -c /tmp/bad-port.toml 2>&1 || true",
    )
    (CAP_DIR / "rogue-port-rejected.log").write_text(rogue_port + "\n")
    c4 = ("not allowed" in rogue_port.lower() or "port" in rogue_port.lower() and "error" in rogue_port.lower())
    summary["check4"] = {"allow_ports_blocked_2222": c4}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — frps allowPorts (18080-18090) rejected rogue port 2222 publishing!")
    if c4:
        passed += 1

    # CHECK 5: Fail-Closed Teardown — Stopping frpc immediately closes :18080; restarting frpc restores HTTP 200!
    dexec(priv, "kill $(pidof frpc) 2>/dev/null || true")
    time.sleep(1.5)
    closed = dexec(wan, "curl -sf --max-time 2 http://172.16.58.10:18080/ >/dev/null 2>&1 && echo OPEN || echo CLOSED")
    dexec(priv, "nohup /usr/local/bin/frpc -c /etc/frp/frpc.toml >/dev/null 2>&1 &")
    time.sleep(2.5)
    restored = dexec(wan, "curl -sS --max-time 4 -o /dev/null -w '%{http_code}' http://172.16.58.10:18080/")
    c5 = (closed == "CLOSED" and restored == "200")
    summary["check5"] = {"frpc_stopped_state": closed, "frpc_restarted_http": restored}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Fail-closed teardown closed :18080 ({closed}) & restart restored HTTP {restored}!")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (TLS :7000 tunnel + :18080 WAN ingress) + frps.log!
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    frps_log = dexec(edge, "cat /var/log/frp/frps.log 2>/dev/null || true")
    (CAP_DIR / "frps-audit.log").write_text(frps_log + "\n")
    pcap_local = CAP_DIR / "frp-tunnel.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/frp-tunnel.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/frp-tunnel.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    p7000 = sum(1 for ln in lines if ".7000" in ln)
    p18080 = sum(1 for ln in lines if ".18080" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 5000 and p7000 >= 25 and p18080 >= 15)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "tls_7000_pkts": p7000, "ingress_18080_pkts": p18080}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live TLS :7000 tunnel & :18080 WAN ingress!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={len(lines)} | p7000={p7000} | p18080={p18080}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "frp-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
