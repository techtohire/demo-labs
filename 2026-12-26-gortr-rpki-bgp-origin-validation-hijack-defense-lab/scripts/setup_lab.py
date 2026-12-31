#!/usr/bin/env python3
"""Provision cloudflare/gortr v0.15.0 RTR server (:8282), FRR bgpd -M rpki ROV on Edge-FRR-AS65601, and Legit/Hijacker peers."""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-gortr-rpki-bgp-origin-validation-hijack-defense-lab")
GORTR_BIN = os.environ.get("GORTR_BIN", "/tmp/ag_probe/gortr/gortr")
RTRDUMP_BIN = os.environ.get("RTRDUMP_BIN", "/tmp/ag_probe/gortr/rtrdump")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "configs")


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"docker exec {cid} failed ({p.returncode}): {cmd}\n{p.stdout}\n{p.stderr}")
    return (p.stdout + p.stderr).strip()


def dcp(src: str, cid: str, dst: str):
    subprocess.run(["docker", "cp", src, f"{cid}:{dst}"], check=True)


def load_vtysh(cid: str, conf_path: str):
    dcp(conf_path, cid, "/tmp/bgp-lab.conf")
    dexec(cid, "awk 'NF && $1!=\"!\" {print}' /tmp/bgp-lab.conf | (echo 'conf t'; cat; echo 'end') | vtysh")


def main():
    if not os.path.exists(GORTR_BIN):
        sys.exit(f"ERROR: gortr binary not found at {GORTR_BIN}. Set GORTR_BIN.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("properties", {}).get("container_id")}

    for name, cmd in {
        "GoRTR-RPKI-Cache": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.163.30.10/24 dev eth0; ip route replace default via 10.163.30.1",
        "Corp-Client": "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.163.10.10/24 dev eth0; ip route replace default via 10.163.10.1",
        "Edge-FRR-AS65601": (
            "for i in eth0 eth1 eth2 eth3; do ip addr flush dev $i; ip link set $i up; done; "
            "ip addr add 10.163.30.1/24 dev eth0; ip addr add 10.163.12.1/30 dev eth1; "
            "ip addr add 10.163.13.1/30 dev eth2; ip addr add 10.163.10.1/24 dev eth3"
        ),
        "Legit-Peer-AS65602": (
            "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.163.12.2/30 dev eth0; "
            "ip addr replace 198.51.100.1/24 dev lo; ip addr replace 203.0.113.1/24 dev lo; "
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null"
        ),
        "Hijacker-AS65666": (
            "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.163.13.2/30 dev eth0; "
            "ip addr replace 198.51.100.1/24 dev lo; ip addr replace 198.51.100.1/25 dev lo; "
            "ip addr replace 203.0.113.1/24 dev lo; sysctl -w net.ipv4.ip_forward=1 >/dev/null"
        ),
    }.items():
        dexec(nodes[name], cmd)
        print(f"Configured {name}")

    dcp(os.path.join(CFG, "edge-frr-fw.sh"), nodes["Edge-FRR-AS65601"], "/tmp/edge-frr-fw.sh")
    print(dexec(nodes["Edge-FRR-AS65601"], "chmod +x /tmp/edge-frr-fw.sh && /tmp/edge-frr-fw.sh"))

    # Start cloudflare/gortr v0.15.0 on GoRTR-RPKI-Cache (:8282 RTR, :8080 Prometheus)
    rtr = nodes["GoRTR-RPKI-Cache"]
    dexec(rtr, "pkill -9 -x gortr 2>/dev/null || true", check=False)
    dexec(rtr, "mkdir -p /etc/gortr")
    dcp(GORTR_BIN, rtr, "/usr/local/bin/gortr")
    dexec(rtr, "chmod +x /usr/local/bin/gortr")
    if os.path.exists(RTRDUMP_BIN):
        dcp(RTRDUMP_BIN, rtr, "/usr/local/bin/rtrdump")
        dexec(rtr, "chmod +x /usr/local/bin/rtrdump")
    dcp(os.path.join(CFG, "rpki-v1.json"), rtr, "/etc/gortr/rpki.json")
    dcp(os.path.join(CFG, "rpki-v2.json"), rtr, "/etc/gortr/rpki-v2.json")
    subprocess.run(
        ["docker", "exec", "-d", rtr, "sh", "-c",
         "/usr/local/bin/gortr -bind 0.0.0.0:8282 -metrics.addr 0.0.0.0:8080 -cache /etc/gortr/rpki.json -verify=false -checktime=false -refresh 2 >/var/log/gortr.log 2>&1"],
        check=True,
    )
    time.sleep(1.5)
    print("Started cloudflare/gortr v0.15.0 on 10.163.30.10:8282 (RTR) & :8080 (metrics)")

    # Start FRR bgpd -M rpki on Edge-FRR-AS65601 + standard bgpd on Legit & Hijacker
    edge = nodes["Edge-FRR-AS65601"]
    dexec(edge, "pkill -9 -x bgpd 2>/dev/null || true", check=False)
    time.sleep(0.4)
    dexec(edge, "/usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1 -M rpki")
    time.sleep(0.8)
    load_vtysh(edge, os.path.join(CFG, "edge-frr-bgp.conf"))

    for rname, cfg_fn in [("Legit-Peer-AS65602", "legit-frr-bgp.conf"), ("Hijacker-AS65666", "hijacker-frr-bgp.conf")]:
        cid = nodes[rname]
        dexec(cid, "pkill -9 -x bgpd 2>/dev/null || true", check=False)
        time.sleep(0.3)
        dexec(cid, "/usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1")
        time.sleep(0.6)
        load_vtysh(cid, os.path.join(CFG, cfg_fn))
        print(f"Started FRR eBGP on {rname}")

    # Wait for RPKI prefix-table & eBGP convergence
    for _ in range(30):
        rpki_tbl = dexec(edge, "vtysh -c 'show rpki prefix-table'", check=False)
        rt = dexec(edge, "ip route show 198.51.100.0/24", check=False)
        if "198.51.100.0" in rpki_tbl and "10.163.12.2" in rt:
            print("RPKI RTR synced & eBGP converged cleanly!")
            break
        time.sleep(0.8)
    else:
        print("WARN: RPKI/BGP still converging:\n", dexec(edge, "vtysh -c 'show rpki prefix-table'", check=False))


if __name__ == "__main__":
    main()
