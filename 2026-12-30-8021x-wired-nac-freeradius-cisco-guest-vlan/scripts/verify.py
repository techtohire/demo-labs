#!/usr/bin/env python3
"""
Automated End-to-End Verification Script for:
  802.1X Wired NAC with Cisco IOSvL2 2020, Cisco IOSv & FreeRADIUS 3 (EAP-PEAP/MSCHAPv2)

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
API = f"{GNS3_SERVER}/v2"
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-8021x-wired-nac-freeradius-cisco-guest-vlan")


def api(method: str, path: str):
    with urllib.request.urlopen(urllib.request.Request(API + path, method=method), timeout=30) as r:
        return json.loads(r.read().decode())


def cisco_show(port: int, cmd: str) -> str:
    s = socket.create_connection(("127.0.0.1", port), timeout=5.0)
    s.settimeout(0.6)
    def drain(d=0.8):
        end = time.time() + d
        buf = b""
        while time.time() < end:
            try:
                c = s.recv(4096)
                if not c:
                    break
                buf += c
            except socket.timeout:
                pass
        return buf.decode(errors="replace")
    for line in ["", "enable", "terminal length 0", cmd]:
        s.sendall((line + "\r\n").encode())
        out = drain(0.9 if line == cmd else 0.4)
    s.close()
    return out


def dexec(cid: str, cmd: str) -> str:
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], text=True, capture_output=True)
    return (p.stdout + p.stderr).strip()


def main():
    projs = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if not projs or projs[0].get("status") != "opened":
        print("FAIL: GNS3 project is not open/running.")
        sys.exit(1)
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    sw_port = nodes["Cisco-Access-SW"]["console"]
    gw_port = nodes["Cisco-Core-GW"]["console"]
    cid_corp = nodes["Corp-Laptop"]["properties"]["container_id"]
    cid_guest = nodes["Unknown-Guest-PC"]["properties"]["container_id"]

    results = []
    gi01 = cisco_show(sw_port, "show authentication sessions interface GigabitEthernet0/1 details")
    results.append(("Gi0/1 Authorized in Dynamic VLAN 10 (corp-eng)", "corp-eng" in gi01 and "Vlan: 10" in gi01 and "Authc Success" in gi01))

    corp_http = dexec(cid_corp, "curl -sS -m 5 http://10.80.20.10:8080/corp-secret")
    results.append(("Corp-Laptop reaches Corp App (:8080) -> CORP_SECRET_APP_OK", "CORP_SECRET_APP_OK" in corp_http))

    gi02 = cisco_show(sw_port, "show authentication sessions interface GigabitEthernet0/2 details")
    results.append(("Gi0/2 Auth-Fail quarantined in Guest VLAN 99", "Vlan: 99" in gi02 and "Authc Failed" in gi02))

    guest_gw = dexec(cid_guest, "ping -c 3 -W 2 10.80.99.1")
    results.append(("Unknown-Guest-PC reaches Guest Gateway 10.80.99.1 (0% loss)", "0% packet loss" in guest_gw))

    guest_corp = dexec(cid_guest, "curl -sS -m 4 http://10.80.20.10:8080/corp-secret")
    acl_out = cisco_show(gw_port, "show access-lists GUEST_IN")
    m = re.search(r"20 deny ip 10\.80\.99\.0 0\.0\.0\.255 10\.80\.20\.0 0\.0\.0\.255 log \((\d+) match", acl_out)
    hits = int(m.group(1)) if m else 0
    results.append((f"Unknown-Guest-PC blocked from Corp App & GUEST_IN hits={hits}", "CORP_SECRET_APP_OK" not in guest_corp and hits > 0))

    passed = sum(1 for _, ok in results if ok)
    for label, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}: {label}")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
