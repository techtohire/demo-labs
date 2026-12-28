#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Headscale v0.29.9, HuJSON ACL policy, API key, Edge-FRR-FW & air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-headscale-mesh-control-plane-acl-shield")
DEMO_DIR = Path(__file__).resolve().parent.parent
HEADSCALE_VERSION = os.environ.get("HEADSCALE_VERSION", "v0.29.9")


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid[:12]} failed ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}")
    return (res.stdout + res.stderr).strip()


def dcp(src: Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def provision_pkgs(cid: str, oob_iface: str, sentinel: str, pkgs: str):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", sentinel], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip route del default 2>/dev/null || true; ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started":
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Admin", "Edge-FRR-FW", "Headscale-Control-Plane", "WAN-Untrusted")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision Headscale v0.29.9, curl & tcpdump via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Corp-Admin"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["WAN-Untrusted"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["Headscale-Control-Plane"], "eth1", "command -v curl", "curl")

    chk_hs = subprocess.run(["docker", "exec", cids["Headscale-Control-Plane"], "sh", "-lc", "test -x /usr/local/bin/headscale"], capture_output=True)
    if chk_hs.returncode != 0:
        ver_bare = HEADSCALE_VERSION.lstrip("v")
        dexec(cids["Headscale-Control-Plane"], "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["Headscale-Control-Plane"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["Headscale-Control-Plane"],
            f"mkdir -p /usr/local/bin && "
            f"curl -fsSL -o /usr/local/bin/headscale https://github.com/juanfont/headscale/releases/download/{HEADSCALE_VERSION}/headscale_{ver_bare}_linux_amd64 && "
            f"chmod +x /usr/local/bin/headscale",
        )
    print("[setup] Headscale v0.29.9, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    for n in ("Corp-Admin", "Headscale-Control-Plane", "WAN-Untrusted"):
        dexec(cids[n], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.75.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.75.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.75.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(cids["Corp-Admin"], "ip addr flush dev eth0; ip addr add 10.75.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.75.10.1")
    dexec(cids["Headscale-Control-Plane"], "ip addr flush dev eth0; ip addr add 172.16.75.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.75.1")
    dexec(cids["WAN-Untrusted"], "ip addr flush dev eth0; ip addr add 10.75.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.75.30.1")

    # 4. Deploy Edge-FRR-FW policy & Headscale config
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    dexec(cids["Headscale-Control-Plane"], "mkdir -p /etc/headscale /var/lib/headscale /var/run/headscale")
    dcp(DEMO_DIR / "configs" / "headscale-config.yaml", cids["Headscale-Control-Plane"], "/etc/headscale/config.yaml")
    dcp(DEMO_DIR / "configs" / "derp.yaml", cids["Headscale-Control-Plane"], "/etc/headscale/derp.yaml")
    dcp(DEMO_DIR / "configs" / "acl-policy.hujson", cids["Headscale-Control-Plane"], "/etc/headscale/acl-policy.hujson")

    # 5. Start Headscale cleanly with fresh SQLite DB
    dexec(cids["Headscale-Control-Plane"], "killall -9 headscale 2>/dev/null || true; rm -rf /var/lib/headscale/* /var/run/headscale/*")
    dexec(cids["Headscale-Control-Plane"], "nohup /usr/local/bin/headscale serve -c /etc/headscale/config.yaml >/tmp/headscale.log 2>&1 </dev/null &")

    # Wait up to 20s for /health
    ready = False
    for _ in range(20):
        out = dexec(cids["Headscale-Control-Plane"], "curl -sS --max-time 2 http://127.0.0.1:8080/health || true", check=False)
        if "pass" in out.lower():
            ready = True
            break
        time.sleep(1.0)
    if not ready:
        log_tail = dexec(cids["Headscale-Control-Plane"], "tail -n 30 /tmp/headscale.log || true", check=False)
        raise RuntimeError(f"Headscale failed to start:\n{log_tail}")

    # 6. Provision tailnet users, HuJSON ACL policy & Bearer API key (stored on Corp-Admin ONLY!)
    dexec(cids["Headscale-Control-Plane"], "headscale -c /etc/headscale/config.yaml users create netops >/dev/null")
    dexec(cids["Headscale-Control-Plane"], "headscale -c /etc/headscale/config.yaml users create secops >/dev/null")
    dexec(cids["Headscale-Control-Plane"], "headscale -c /etc/headscale/config.yaml policy set -f /etc/headscale/acl-policy.hujson >/dev/null")
    api_key = dexec(cids["Headscale-Control-Plane"], "headscale -c /etc/headscale/config.yaml apikeys create --expiration 24h").strip().splitlines()[-1].strip()
    dexec(cids["Corp-Admin"], f"printf '%s' '{api_key}' > /etc/headscale-api.key && chmod 600 /etc/headscale-api.key")

    ver = dexec(cids["Headscale-Control-Plane"], "headscale version | head -n1")
    print(f"[setup] {ver} + users (netops, secops) + HuJSON ACL + API key live & air-gapped!")


if __name__ == "__main__":
    main()
