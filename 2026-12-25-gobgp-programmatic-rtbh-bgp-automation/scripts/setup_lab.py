#!/usr/bin/env python3
"""Provision GNS3 nodes with osrg/gobgp v4.12.0 (AS 65400), Edge-FRR-GW RTBH (AS 65401), and Protected-App VIP."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-gobgp-programmatic-rtbh-bgp-automation"
GOBGP_VERSION = os.environ.get("GOBGP_VERSION", "4.12.0")
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = BASE_DIR / "configs"


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_containers():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found; run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    return pid, {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed on {cid[:12]}:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.stdout.strip()


def dcp(local_path, cid, remote_path):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure 3 subnets + Protected-App VIP (172.16.34.100/32)
    dexec(
        cids["Edge-FRR-GW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.34.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 10.34.30.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 172.16.34.1/24 dev eth2",
    )
    dexec(
        cids["GoBGP-Controller"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.34.10.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["Attacker-WAN"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.34.30.10/24 dev eth0; "
        "ip route replace 172.16.34.0/24 via 10.34.30.1",
    )
    dexec(
        cids["Protected-App"],
        "ip addr flush dev eth0; ip link set eth0 up; "
        "ip addr add 172.16.34.10/24 dev eth0; "
        "ip addr add 172.16.34.100/24 dev eth0; "
        "ip addr del 172.16.34.100/32 dev lo 2>/dev/null || true; "
        "ip route replace default via 172.16.34.1",
    )
    print("[1/5] Configured 3-zone routing & Protected-App VIP (172.16.34.100/32)")

    # 2. Download official osrg/gobgp v4.12.0 static binaries (gobgpd + gobgp) via OOB-NAT
    ctrl_cid = cids["GoBGP-Controller"]
    has_gobgp = dexec(ctrl_cid, "test -x /usr/local/bin/gobgpd && echo yes || echo no")
    if has_gobgp != "yes":
        print(f"[2/5] Installing curl & downloading GoBGP v{GOBGP_VERSION} via OOB-NAT...")
        dexec(
            ctrl_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /tmp/gdl /etc/gobgp && "
            f"curl -fsSL https://github.com/osrg/gobgp/releases/download/v{GOBGP_VERSION}/gobgp_{GOBGP_VERSION}_linux_amd64.tar.gz "
            f"| tar -xz -C /tmp/gdl && "
            f"mv /tmp/gdl/gobgp /tmp/gdl/gobgpd /usr/local/bin/ && "
            f"chmod +x /usr/local/bin/gobgp /usr/local/bin/gobgpd && rm -rf /tmp/gdl",
        )
    else:
        dexec(ctrl_cid, "mkdir -p /etc/gobgp")

    # Shut down temporary OOB-NAT immediately so BGP automation runs 100% air-gapped!
    dexec(ctrl_cid, "ip link set eth1 down")

    # 3. Configure FRR RTBH policy on Edge-FRR-GW (never restart frrinit.sh; push cleanly via vtysh!)
    gw_cid = cids["Edge-FRR-GW"]
    dexec(
        gw_cid,
        "pgrep -x bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1; "
        "vtysh -c 'configure terminal' "
        "-c 'ip route 192.0.2.1/32 blackhole' "
        "-c 'no ip route 172.16.34.100/32 172.16.34.10' "
        "-c 'bgp community-list standard RTBH-TRIGGER permit 65400:666' "
        "-c 'route-map GOBGP-RTBH-IN permit 10' "
        "-c ' match community RTBH-TRIGGER' "
        "-c ' set ip next-hop 192.0.2.1' "
        "-c 'exit' "
        "-c 'route-map GOBGP-RTBH-IN permit 20' "
        "-c 'exit' "
        "-c 'router bgp 65401' "
        "-c ' bgp router-id 10.34.10.1' "
        "-c ' no bgp ebgp-requires-policy' "
        "-c ' neighbor 10.34.10.10 remote-as 65400' "
        "-c ' neighbor 10.34.10.10 ebgp-multihop 2' "
        "-c ' neighbor 10.34.10.10 description GoBGP-v4.12-RTBH-Controller' "
        "-c ' neighbor 10.34.10.10 timers 5 15' "
        "-c ' address-family ipv4 unicast' "
        "-c '  neighbor 10.34.10.10 route-map GOBGP-RTBH-IN in' "
        "-c ' end' -c 'write memory'",
    )
    print("[2/5] Configured Edge-FRR-GW AS 65401 RTBH route-map (community 65400:666 -> blackhole 192.0.2.1)")

    # 4. Deploy gobgpd.toml & launch gobgpd v4.12.0 (AS 65400) on GoBGP-Controller
    dcp(CFG_DIR / "gobgpd.toml", ctrl_cid, "/etc/gobgp/gobgpd.toml")
    dexec(ctrl_cid, "killall gobgpd 2>/dev/null || true")
    dstart(ctrl_cid, "/usr/local/bin/gobgpd -f /etc/gobgp/gobgpd.toml >/tmp/gobgpd.log 2>&1")

    # 5. Start lightweight HTTP service on Protected-App (:8080)
    app_cid = cids["Protected-App"]
    dexec(app_cid, "killall python3 2>/dev/null || true")
    dstart(
        app_cid,
        "python3 -c 'import http.server; "
        "H=type(\"H\",(http.server.BaseHTTPRequestHandler,),{\"log_message\":lambda *a:None,"
        "\"do_GET\":lambda s:(s.send_response(200),s.end_headers(),s.wfile.write(b\"PROTECTED_VIP_ONLINE_200_OK\\n\"))}); "
        "http.server.ThreadingHTTPServer((\"0.0.0.0\",8080),H).serve_forever()'",
    )

    time.sleep(3.5)
    ver = dexec(ctrl_cid, "/usr/local/bin/gobgp --version")
    print(f"[3/5] GoBGP ready: {ver} | OOB-eth1=down")
    print("[4/5] Protected-App HTTP :8080 listening on 172.16.34.10 & VIP 172.16.34.100")
    print("[5/5] Setup complete — ready for scripts/verify.py")


if __name__ == "__main__":
    main()
