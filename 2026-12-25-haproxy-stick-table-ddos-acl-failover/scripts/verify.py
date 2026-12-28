#!/usr/bin/env python3
"""Automated 6-check verification for HAProxy Stick-Table DDoS Rate Limit, L7 ACLs & Active Failover lab."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-haproxy-stick-table-ddos-acl-failover"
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


def http_from_src(cli_cid, src_ip, path):
    cmd = (
        "python3 - <<'PY'\n"
        "import http.client\n"
        f"c = http.client.HTTPConnection('172.16.37.10', 80, timeout=3, source_address=({src_ip!r}, 0))\n"
        f"c.request('GET', {path!r})\n"
        "r = c.getresponse()\n"
        "print(r.status, r.read().decode('utf-8','ignore').strip())\n"
        "PY"
    )
    _, out, _ = dexec(cli_cid, cmd)
    parts = out.split(" ", 1)
    return int(parts[0]), (parts[1] if len(parts) > 1 else "")


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    cli_cid = cids["Client-Attacker"]
    hap_cid = cids["HAProxy-Edge"]
    ba_cid = cids["Backend-A"]
    passed = 0

    # Find Edge-FRR-FW <-> HAProxy-Edge link for wire PCAP
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    fw_nid = by_name["Edge-FRR-FW"]["node_id"]
    hap_nid = by_name["HAProxy-Edge"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {fw_nid, hap_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: HAProxy valid config, air-gapped OOB-NAT down & direct Client -> Backend-A bypass BLOCKED
    _, ver, _ = dexec(hap_cid, "haproxy -v | head -n 1")
    _, eth1_st, _ = dexec(hap_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    _, bypass_st, _ = dexec(
        cli_cid,
        "python3 -c 'import socket; s=socket.socket(); s.settimeout(1.2); "
        "rc=s.connect_ex((\"10.37.20.10\",8080)); print(\"BLOCKED\" if rc!=0 else \"EXPOSED\")'",
    )
    c1 = ("HAProxy" in ver) and (eth1_st.strip() == "down") and (bypass_st.strip() == "BLOCKED")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — HAProxy ready, air-gapped & direct Client -> Backend bypass BLOCKED")
    print(f"    ver={ver} | OOB-eth1={eth1_st.strip()} | direct_bypass={bypass_st.strip()}")
    if c1:
        passed += 1

    # Clear stick-table cleanly & start native GNS3 wire capture
    dexec(hap_cid, "echo 'clear table fe_edge' | socat stdio /var/run/haproxy.sock", check=False)
    cap_file = "haproxy-edge-defense.pcap"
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

    # CHECK 2: Round-robin load balancing from benign IP (10.37.30.20) hits BOTH backend-a & backend-b
    seen_backends = set()
    ok_rr = 0
    for i in range(4):
        code, body = http_from_src(cli_cid, "10.37.30.20", f"/app?i={i}")
        if code == 200:
            ok_rr += 1
            seen_backends.add(json.loads(body).get("backend"))
    c2 = (ok_rr == 4) and (seen_backends == {"backend-a", "backend-b"})
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — HAProxy round-robin balances benign traffic cleanly across both backends")
    print(f"    ok={ok_rr}/4 | backends_hit={sorted(seen_backends)}")
    if c2:
        passed += 1

    # CHECK 3: L7 Security ACLs block /admin, /.env & SQLi probes with HTTP 403 Forbidden
    acl_codes = {}
    for pth in ("/admin", "/.env", "/search?q=1+UNION+SELECT+1"):
        code, _ = http_from_src(cli_cid, "10.37.30.10", pth)
        acl_codes[pth] = code
    c3 = all(v == 403 for v in acl_codes.values())
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — HAProxy L7 ACLs block /admin, /.env & SQLi probes with HTTP 403")
    print(f"    acl_responses={acl_codes}")
    if c3:
        passed += 1

    # CHECK 4: Surgical Per-IP Stick-Table DDoS Rate Limiting (attacker .10 -> 429; benign .20 -> 200 OK!)
    burst_script = r"""
import http.client
codes = []
for i in range(16):
    c = http.client.HTTPConnection('172.16.37.10', 80, timeout=3, source_address=('10.37.30.10', 0))
    c.request('GET', f'/flood?n={i}')
    r = c.getresponse()
    r.read()
    codes.append(r.status)
print(codes.count(200), codes.count(429))
"""
    _, burst_out, _ = dexec(cli_cid, f"python3 - <<'PY'\n{burst_script}\nPY")
    ok_200, blocked_429 = map(int, burst_out.split())
    benign_code, _ = http_from_src(cli_cid, "10.37.30.20", "/benign-check")
    _, stick_tbl, _ = dexec(hap_cid, "echo 'show table fe_edge' | socat stdio /var/run/haproxy.sock")
    (CAP_DIR / "haproxy-stick-table.txt").write_text(stick_tbl + "\n")
    c4 = (blocked_429 >= 8) and (benign_code == 200) and ("10.37.30.10" in stick_tbl)
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Stick-table rate limits attacker .10 (HTTP 429) while benign .20 stays 200 OK")
    print(f"    attacker_200={ok_200} | attacker_429={blocked_429} | benign_ip_code={benign_code}")
    if c4:
        passed += 1

    # CHECK 5: Live Backend-A Crash -> Active /health check marks DOWN -> 4/4 traffic fails over to Backend-B!
    dexec(ba_cid, "killall python3 2>/dev/null || true")
    time.sleep(3.0)  # inter 1s fall 2 -> ~2s detection
    failover_backends = []
    failover_ok = 0
    for i in range(3):
        code, body = http_from_src(cli_cid, "10.37.30.20", f"/failover?i={i}")
        if code == 200:
            failover_ok += 1
            failover_backends.append(json.loads(body).get("backend"))
    _, stats_csv, _ = dexec(hap_cid, "curl -fsS 'http://127.0.0.1:8404/stats;csv'")
    (CAP_DIR / "haproxy-stats.csv").write_text(stats_csv + "\n")
    ba_down = any("be_apps,backend-a," in l and ",DOWN," in l for l in stats_csv.splitlines())
    bb_up = any("be_apps,backend-b," in l and ",UP," in l for l in stats_csv.splitlines())
    c5 = (failover_ok == 3) and (set(failover_backends) == {"backend-b"}) and ba_down and bb_up
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Active health check detects Backend-A crash & fails over 100% to Backend-B")
    print(f"    failover_ok={failover_ok}/3 | backends={failover_backends} | stats_a_down={ba_down} | stats_b_up={bb_up}")
    if c5:
        passed += 1

    # CHECK 6: Stop wire capture & save PCAP + audit JSON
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

    audit = {
        "tool": ver,
        "direct_bypass": bypass_st.strip(),
        "round_robin_backends": sorted(seen_backends),
        "acl_403_tests": acl_codes,
        "ddos_attacker_429": blocked_429,
        "benign_ip_preserved": benign_code == 200,
        "failover_backend_a_down": ba_down,
        "failover_ok_to_b": failover_ok,
        "pcap_bytes": pcap_bytes,
    }
    (CAP_DIR / "haproxy-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    c6 = pcap_bytes >= 4000
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire-level HAProxy edge defense PCAP, stick-table & CSV stats captured")
    print(f"    pcap_bytes={pcap_bytes}")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
