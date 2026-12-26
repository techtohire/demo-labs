#!/usr/bin/env python3
"""Automated end-to-end verification for the Suricata Routed IDS/IPS GNS3 lab.

Tests:
  1. eBGP control-plane convergence across Edge-R1 (AS 65100), IDS-FW (AS 65150), Core-R2 (AS 65200)
  2. Zone segmentation (WAN -> DMZ allowed; DMZ -> Corp allowed; WAN -> Corp blocked)
  3. Live Suricata IDS detection of all 5 attack/policy signatures in EVE JSON
  4. Live Suricata inline NFQUEUE IPS active-drop test (drops SQLi while passing benign HTTP)

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-suricata-routed-ids-ips")


def get_containers():
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects", timeout=30) as resp:
        projects = json.loads(resp.read().decode("utf-8"))
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found.")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{proj['project_id']}/nodes", timeout=30) as resp:
        nodes = json.loads(resp.read().decode("utf-8"))
    return proj["project_id"], {
        n["name"]: n["properties"]["container_id"]
        for n in nodes
        if n.get("node_type") == "docker" and n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def http_get(cid: str, host: str, port: int, path: str, headers=None, timeout: float = 3.0):
    hdr_json = json.dumps(headers or {})
    py = (
        "import http.client, json; "
        f"c = http.client.HTTPConnection({host!r}, {port}, timeout={timeout}); "
        f"c.request('GET', {path!r}, headers=json.loads({hdr_json!r})); "
        "r = c.getresponse(); print(r.status)"
    )
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", py], capture_output=True, text=True)
    return res.returncode, res.stdout.strip()


def record(results, name: str, ok: bool, detail: str):
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name}: {detail}")
    results.append((name, ok, detail))


def main():
    results = []
    pid, c = get_containers()
    print(f"=== Verifying {PROJECT_NAME} ({pid}) ===\n")

    # 1. Verify eBGP neighbors & learned routes
    bgp_ids = dexec(c["IDS-FW"], "vtysh -c 'show ip bgp summary json'").stdout
    bgp_data = json.loads(bgp_ids)
    peers = bgp_data.get("ipv4Unicast", {}).get("peers", {})
    p_edge = peers.get("10.255.1.1", {}).get("state") == "Established"
    p_core = peers.get("10.255.2.2", {}).get("state") == "Established"
    record(results, "eBGP Peering (Edge-R1 <-> IDS-FW <-> Core-R2)", p_edge and p_core,
           f"Edge-R1={peers.get('10.255.1.1', {}).get('state')}, Core-R2={peers.get('10.255.2.2', {}).get('state')}")

    routes_edge = dexec(c["Edge-R1"], "vtysh -c 'show ip route bgp'").stdout
    has_dmz = "172.16.10.0/24" in routes_edge
    has_corp = "10.10.20.0/24" in routes_edge
    record(results, "BGP Route Propagation on Edge-R1", has_dmz and has_corp,
           f"172.16.10.0/24={has_dmz}, 10.10.20.0/24={has_corp}")

    # 2. Verify zone firewall segmentation
    rc_wan_dmz, code_wan_dmz = http_get(c["WAN-Client"], "172.16.10.10", 8080, "/api/health")
    record(results, "Zone Policy: WAN -> DMZ HTTP/8080 Allowed", rc_wan_dmz == 0 and code_wan_dmz == "200",
           f"HTTP status={code_wan_dmz or 'ERR'}")

    rc_dmz_corp, code_dmz_corp = http_get(c["DMZ-Web"], "10.10.20.10", 8000, "/internal/status")
    record(results, "Zone Policy: DMZ -> Corp HTTP/8000 Allowed", rc_dmz_corp == 0 and code_dmz_corp == "200",
           f"HTTP status={code_dmz_corp or 'ERR'}")

    rc_wan_corp, _ = http_get(c["WAN-Client"], "10.10.20.10", 8000, "/internal/status", timeout=2.0)
    record(results, "Zone Policy: Direct WAN -> Corp Blocked", rc_wan_corp != 0,
           f"Direct connection blocked as expected (rc={rc_wan_corp})")

    # 3. Clear Suricata logs and replay all attack scenarios in IDS mode
    dexec(c["IDS-FW"], "truncate -s 0 /var/log/suricata/eve.json /var/log/suricata/fast.log")
    subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "attack_replay.py")],
                   check=True, stdout=subprocess.DEVNULL)
    time.sleep(2)

    eve_raw = dexec(c["IDS-FW"], "cat /var/log/suricata/eve.json").stdout
    alerts = []
    for line in eve_raw.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
            if obj.get("event_type") == "alert":
                alerts.append(obj)
        except json.JSONDecodeError:
            pass

    seen_sids = sorted({a["alert"]["signature_id"] for a in alerts})
    expected_sids = [1000001, 1000002, 1000003, 1000004, 1000005]
    missing = [s for s in expected_sids if s not in seen_sids]
    record(results, "Suricata IDS Detection (All 5 Custom SIDs)", len(missing) == 0,
           f"Observed SIDs={seen_sids}, total_alerts={len(alerts)}")

    # 4. Inline NFQUEUE IPS Mode Verification (switch SID 1000001 to 'drop')
    dexec(c["IDS-FW"], "pkill -x suricata || true; rm -f /var/run/suricata.pid")
    time.sleep(1)
    dexec(c["IDS-FW"], "sed 's/^alert http \\$EXTERNAL_NET any -> 172.16.10.10 8080/drop http $EXTERNAL_NET any -> 172.16.10.10 8080/' /etc/suricata/rules/local.rules > /etc/suricata/rules/ips.rules")
    dexec(c["IDS-FW"], "sed 's/local.rules/ips.rules/' /etc/suricata/suricata-lab.yaml > /etc/suricata/suricata-ips.yaml")
    dexec(c["IDS-FW"], "truncate -s 0 /var/log/suricata/eve.json /var/log/suricata/fast.log")
    nfq_res = dexec(c["IDS-FW"], "/root/IDS-FW-nftables.sh ips")
    ips_start = dexec(c["IDS-FW"], "suricata -c /etc/suricata/suricata-ips.yaml -q 0 --pidfile /var/run/suricata.pid -D")
    time.sleep(3)

    if nfq_res.returncode == 0 and ips_start.returncode == 0:
        rc_clean, code_clean = http_get(c["WAN-Client"], "172.16.10.10", 8080, "/api/health", timeout=3.0)
        rc_sqli, code_sqli = http_get(
            c["WAN-Client"], "172.16.10.10", 8080,
            "/api/users?id=1%20UNION%20SELECT%20username,password%20FROM%20users",
            timeout=2.5,
        )
        time.sleep(1)
        eve_ips = dexec(c["IDS-FW"], "cat /var/log/suricata/eve.json").stdout
        dropped_events = [
            json.loads(l) for l in eve_ips.splitlines()
            if l.strip() and '"event_type":"alert"' in l and '"action":"blocked"' in l
        ]
        ips_ok = (rc_clean == 0 and code_clean == "200") and (rc_sqli != 0) and (len(dropped_events) >= 1)
        record(results, "Suricata Inline NFQUEUE IPS Active Drop", ips_ok,
               f"clean_http={code_clean}, sqli_blocked={rc_sqli != 0}, blocked_eve_events={len(dropped_events)}")
    else:
        record(results, "Suricata Inline NFQUEUE IPS Active Drop", False,
               f"NFQ setup failed: {nfq_res.stderr} {ips_start.stderr}")

    # Restore IDS mode cleanly after IPS verification
    dexec(c["IDS-FW"], "pkill -x suricata || true; rm -f /var/run/suricata.pid")
    time.sleep(1)
    dexec(c["IDS-FW"], "/root/IDS-FW-nftables.sh ids")
    dexec(c["IDS-FW"], "suricata -c /etc/suricata/suricata-lab.yaml --af-packet --pidfile /var/run/suricata.pid -D")
    time.sleep(3)

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n=== SUMMARY: {passed}/{total} CHECKS PASSED ===")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
