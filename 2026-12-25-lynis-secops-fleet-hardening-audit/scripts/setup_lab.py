#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Lynis 3.1.7, OpenSSH baseline, SOC Compliance Hub, and air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-lynis-secops-fleet-hardening-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent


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
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("SOC-Compliance-Hub", "Edge-FRR-FW", "DMZ-App-Host", "WAN-Attacker")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Install packages & Lynis 3.1.7 via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["WAN-Attacker"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["SOC-Compliance-Hub"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["DMZ-App-Host"], "eth1", "test -x /usr/sbin/sshd && command -v curl && ps --version >/dev/null 2>&1", "openssh-server procps curl tar bash")

    chk_lynis = subprocess.run(["docker", "exec", cids["DMZ-App-Host"], "sh", "-lc", "test -x /opt/lynis/lynis"], capture_output=True)
    if chk_lynis.returncode != 0:
        dexec(cids["DMZ-App-Host"], "ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["DMZ-App-Host"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["DMZ-App-Host"],
            "mkdir -p /opt/lynis && rm -rf /opt/lynis/* && "
            "curl -fsSL https://api.github.com/repos/CISOfy/lynis/tarball/3.1.7 | tar -xz --strip-components=1 -C /opt/lynis && "
            "chmod +x /opt/lynis/lynis",
        )
    print("[setup] Lynis 3.1.7, OpenSSH, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["SOC-Compliance-Hub"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["DMZ-App-Host"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["WAN-Attacker"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.65.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.65.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.65.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["SOC-Compliance-Hub"],
        "ip addr flush dev eth0; ip addr add 10.65.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.65.10.1",
    )
    dexec(
        cids["DMZ-App-Host"],
        "ip addr flush dev eth0; ip addr add 172.16.65.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.65.1",
    )
    dexec(
        cids["WAN-Attacker"],
        "ip addr flush dev eth0; ip addr add 10.65.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.65.30.1",
    )

    # 4. Deploy Edge-FRR-FW segmentation policy
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # 5. Start SOC Compliance Hub API on 10.65.10.10:8080
    dcp(DEMO_DIR / "configs" / "compliance_hub.py", cids["SOC-Compliance-Hub"], "/etc/compliance_hub.py")
    dexec(cids["SOC-Compliance-Hub"], "pkill -f '[c]ompliance_hub.py' || true")
    dexec(cids["SOC-Compliance-Hub"], "nohup python3 /etc/compliance_hub.py >/dev/null 2>&1 </dev/null &")
    time.sleep(1)

    # 6. Stage Phase 1 & Phase 2 SSH configs and boot baseline sshd on DMZ-App-Host
    dexec(cids["DMZ-App-Host"], "mkdir -p /etc/ssh && test -f /etc/ssh/ssh_host_ed25519_key || ssh-keygen -A")
    dcp(DEMO_DIR / "configs" / "sshd-baseline.conf", cids["DMZ-App-Host"], "/etc/ssh/sshd-baseline.conf")
    dcp(DEMO_DIR / "configs" / "sshd-hardened.conf", cids["DMZ-App-Host"], "/etc/ssh/sshd-hardened.conf")
    dexec(cids["DMZ-App-Host"], "cp /etc/ssh/sshd-baseline.conf /etc/ssh/sshd_config && chmod 644 /etc/ssh/sshd_config && rm -f /etc/issue /etc/issue.net")
    dexec(cids["DMZ-App-Host"], "pkill -x sshd || true; /usr/sbin/sshd")

    ver = dexec(cids["DMZ-App-Host"], "cd /opt/lynis && ./lynis show version")
    print(f"[setup] Lynis v{ver} + SOC-Compliance-Hub (:8080) + DMZ baseline live & air-gapped!")


if __name__ == "__main__":
    main()
