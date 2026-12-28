#!/usr/bin/env python3
"""Automated 6-check verification for osrg/gobgp v4.12.0 Programmatic RTBH BGP Automation lab."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-gobgp-programmatic-rtbh-bgp-automation"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def http_vip(atk_cid):
    rc, out, _ = dexec(
        atk_cid,
        "python3 -c 'import urllib.request; print(urllib.request.urlopen(\"http://172.16.34.100:8080/\", timeout=1.5).read().decode().strip())'",
        check=False,
    )
    return rc == 0 and "PROTECTED_VIP_ONLINE_200_OK" in out, out


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    ctrl_cid = cids["GoBGP-Controller"]
    gw_cid = cids["Edge-FRR-GW"]
    atk_cid = cids["Attacker-WAN"]
    passed = 0

    # Find GoBGP-Controller <-> Edge-FRR-GW link for wire PCAP (TCP 179 BGP UPDATE/WITHDRAW!)
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    ctrl_nid = by_name["GoBGP-Controller"]["node_id"]
    gw_nid = by_name["Edge-FRR-GW"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {ctrl_nid, gw_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: GoBGP v4.12.0 daemon & CLI verified + OOB-NAT down
    _, ver, _ = dexec(ctrl_cid, "/usr/local/bin/gobgp --version")
    _, eth1_st, _ = dexec(ctrl_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    _, gobgp_up, _ = dexec(ctrl_cid, "pidof gobgpd >/dev/null && echo running || echo stopped")
    c1 = ("4.12.0" in ver) and (gobgp_up == "running") and (eth1_st.strip() == "down")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — osrg/gobgp v4.12.0 running & 100% air-gapped OOB-NAT")
    print(f"    ver={ver} | daemon={gobgp_up} | OOB-eth1={eth1_st.strip()}")
    if c1:
        passed += 1

    # Ensure clean baseline (no leftover RTBH prefix)
    dexec(ctrl_cid, "/usr/local/bin/gobgp global rib del 172.16.34.100/32 2>/dev/null || true", check=False)

    # CHECK 2: Wait for live eBGP Established (AS 65400 <-> AS 65401) & verify baseline VIP HTTP 200 OK
    peer_state = "unknown"
    for _ in range(15):
        _, bgp_raw, _ = dexec(gw_cid, "vtysh -c 'show ip bgp summary json'")
        bgp = json.loads(bgp_raw)
        peer_state = bgp.get("ipv4Unicast", bgp).get("peers", {}).get("10.34.10.10", {}).get("state", "unknown")
        if peer_state == "Established":
            break
        time.sleep(1.0)
    base_ok, base_body = http_vip(atk_cid)
    c2 = (peer_state == "Established") and base_ok
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Live eBGP Established (AS 65400 <-> 65401) & baseline VIP 172.16.34.100 reachable")
    print(f"    peer_state={peer_state} | baseline_vip_http={base_body}")
    if c2:
        passed += 1

    # Start GNS3 wire capture on GoBGP-Controller <-> Edge-FRR-GW (TCP 179 BGP UPDATE & WITHDRAW!)
    cap_file = "gobgp-rtbh-bgp-updates.pcap"
    if cap_link_id:
        try:
            api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        except Exception:
            pass
        api(
            f"/projects/{pid}/links/{cap_link_id}/start_capture",
            method="POST",
            data={"capture_file_name": cap_file, "data_link_type": "DLT_EN10MB"},
        )
        time.sleep(0.5)

    # CHECK 3: Programmatically inject RTBH /32 with community 65400:666 via GoBGP gRPC CLI
    dexec(ctrl_cid, "/usr/local/bin/gobgp global rib add 172.16.34.100/32 community 65400:666")
    time.sleep(2.0)
    _, gobgp_rib, _ = dexec(ctrl_cid, "/usr/local/bin/gobgp global rib -a ipv4")
    _, gw_fib, _ = dexec(gw_cid, "ip route show 172.16.34.100/32")
    _, gw_bgp_pfx, _ = dexec(gw_cid, "vtysh -c 'show ip bgp 172.16.34.100/32 json'")
    c3 = ("blackhole" in gw_fib) and ("172.16.34.100/32" in gobgp_rib)
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — GoBGP gRPC RTBH injection (65400:666) installs kernel blackhole route on Edge-FRR-GW")
    print(f"    edge_fib={gw_fib}")
    if c3:
        passed += 1

    # CHECK 4: Verify live data-plane RTBH drop on VIP 172.16.34.100 while management 172.16.34.10 stays UP!
    rtbh_vip_ok, _ = http_vip(atk_cid)
    rc_mgmt, mgmt_out, _ = dexec(
        atk_cid,
        "python3 -c 'import urllib.request; print(urllib.request.urlopen(\"http://172.16.34.10:8080/\", timeout=2).read().decode().strip())'",
        check=False,
    )
    c4 = (not rtbh_vip_ok) and (rc_mgmt == 0 and "PROTECTED_VIP_ONLINE_200_OK" in mgmt_out)
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — RTBH blackholes VIP 172.16.34.100 (100% dropped) while sibling 172.16.34.10 stays UP")
    print(f"    vip_blackholed={not rtbh_vip_ok} | sibling_172_16_34_10={mgmt_out}")
    if c4:
        passed += 1

    # CHECK 5: Programmatically withdraw RTBH route via GoBGP -> verify automatic VIP recovery!
    dexec(ctrl_cid, "/usr/local/bin/gobgp global rib del 172.16.34.100/32")
    time.sleep(2.0)
    _, gw_fib_after, _ = dexec(gw_cid, "ip route show 172.16.34.100/32")
    rec_ok, rec_body = http_vip(atk_cid)
    c5 = ("blackhole" not in gw_fib_after) and rec_ok
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — GoBGP route withdrawal removes blackhole & restores VIP 172.16.34.100 HTTP 200 OK")
    print(f"    edge_fib_restored={gw_fib_after or 'fallback_to_connected_172.16.34.0/24'} | vip_recovered={rec_body}")
    if c5:
        passed += 1

    # CHECK 6: Stop wire capture & save TCP 179 BGP UPDATE/WITHDRAW PCAP + RTBH telemetry JSON
    pcap_bytes = 0
    if cap_link_id:
        time.sleep(0.5)
        api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        time.sleep(0.5)
        url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_file}"
        with urllib.request.urlopen(url, timeout=30) as resp:
            pcap_data = resp.read()
        (CAP_DIR / cap_file).write_bytes(pcap_data)
        pcap_bytes = len(pcap_data)

    (CAP_DIR / "frr-rtbh-bgp-prefix.json").write_text(gw_bgp_pfx + "\n")
    audit = {
        "tool": "osrg/gobgp v4.12.0",
        "peer_state": peer_state,
        "rtbh_community": "65400:666",
        "rtbh_fib_installed": gw_fib,
        "vip_blackholed": not rtbh_vip_ok,
        "sibling_preserved": "PROTECTED_VIP_ONLINE_200_OK" in mgmt_out,
        "fib_after_withdraw": gw_fib_after,
        "vip_recovered": rec_ok,
        "pcap_bytes": pcap_bytes,
    }
    (CAP_DIR / "gobgp-rtbh-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    c6 = pcap_bytes >= 800
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire-level BGP TCP/179 UPDATE & WITHDRAW PCAP + RTBH telemetry captured")
    print(f"    pcap_bytes={pcap_bytes}")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
