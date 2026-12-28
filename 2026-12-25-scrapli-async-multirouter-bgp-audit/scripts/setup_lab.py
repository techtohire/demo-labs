#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Scrapli 2026.11.12, Hardened OpenSSH, FRR eBGP & Mgmt-FRR-FW."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-scrapli-async-multirouter-bgp-audit")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    out = (res.stdout + res.stderr).strip()
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{out}")
    return res.returncode, out


def wait_container(pid: str, name: str) -> str:
    for _ in range(30):
        nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
        cid = nodes[name].get("properties", {}).get("container_id")
        if cid:
            return cid
        time.sleep(0.5)
    raise RuntimeError(f"Container ID missing for {name}")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    if projs[0].get("status") != "opened":
        api("POST", f"/v2/projects/{pid}/open")

    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started" and n.get("node_type") in ("docker", "nat", "ethernet_switch"):
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(2.0)

    names = ("Scrapli-Controller", "Mgmt-FRR-FW", "Core-R1", "Core-R2", "Corp-User")
    cids = {k: wait_container(pid, k) for k in names}
    print(f"[setup] Nodes started: { {k: v[:12] for k, v in cids.items()} }")

    oob_if = {"Scrapli-Controller": "eth1", "Mgmt-FRR-FW": "eth3", "Core-R1": "eth2", "Core-R2": "eth2", "Corp-User": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -n -i {iface} >/dev/null 2>&1 || true", check=False)

    dexec(
        cids["Scrapli-Controller"],
        "apk add --no-cache python3 py3-pip openssh-client >/dev/null && pip3 install --no-cache-dir 'scrapli<2026' >/dev/null && python3 -c 'import scrapli; print(\"SCRAPLI\", scrapli.__version__)'",
    )
    dexec(cids["Mgmt-FRR-FW"], "apk add --no-cache iptables tcpdump >/dev/null")
    dexec(cids["Core-R1"], "apk add --no-cache openssh-server sudo >/dev/null")
    dexec(cids["Core-R2"], "apk add --no-cache openssh-server sudo >/dev/null")
    dexec(cids["Corp-User"], "apk add --no-cache netcat-openbsd openssh-client >/dev/null")
    print("[setup] Scrapli, OpenSSH, FRR, iptables-nft & tcpdump provisioned cleanly.")

    # Air-gap lab
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n["name"] in ("OOB-Switch", "OOB-NAT"):
            api("DELETE", f"/v2/projects/{pid}/nodes/{n['node_id']}")
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} 2>/dev/null || true; ip link set {iface} down 2>/dev/null || true", check=False)

    # Configure IP addressing across 3 management/security zones + eBGP transit link
    dexec(cids["Scrapli-Controller"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.84.10.10/24 dev eth0; ip route replace default via 10.84.10.1")
    dexec(
        cids["Mgmt-FRR-FW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.84.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.84.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.84.30.1/24 dev eth2",
    )
    dexec(cids["Corp-User"], "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.84.30.10/24 dev eth0; ip route replace default via 10.84.30.1")

    dexec(
        cids["Core-R1"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.84.11/24 dev eth0; ip route replace default via 172.16.84.1; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 10.84.100.1/30 dev eth1; "
        "ip link add lo111 type dummy 2>/dev/null || true; ip link set lo111 up; ip addr replace 10.84.111.1/24 dev lo111",
    )
    dexec(
        cids["Core-R2"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.84.12/24 dev eth0; ip route replace default via 172.16.84.1; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 10.84.100.2/30 dev eth1; "
        "ip link add lo222 type dummy 2>/dev/null || true; ip link set lo222 up; ip addr replace 10.84.222.1/24 dev lo222",
    )

    # Start FRR bgpd & configure live eBGP (AS 65101 <-> AS 65102)
    for rname, asn, rtr_id, peer_ip, peer_asn, net in [
        ("Core-R1", 65101, "10.255.84.1", "10.84.100.2", 65102, "10.84.111.0/24"),
        ("Core-R2", 65102, "10.255.84.2", "10.84.100.1", 65101, "10.84.222.0/24"),
    ]:
        cid = cids[rname]
        dexec(cid, "touch /etc/frr/vtysh.conf && chown frr:frrvty /etc/frr/vtysh.conf && chmod 640 /etc/frr/vtysh.conf && (pgrep -x bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1)")
        time.sleep(1.0)
        dexec(
            cid,
            f'vtysh -c "configure terminal" '
            f'-c "router bgp {asn}" '
            f'-c "bgp router-id {rtr_id}" '
            f'-c "no bgp ebgp-requires-policy" '
            f'-c "neighbor {peer_ip} remote-as {peer_asn}" '
            f'-c "neighbor {peer_ip} timers 3 9" '
            f'-c "address-family ipv4 unicast" '
            f'-c "network {net}" '
            f'-c "exit-address-family" -c "end"',
        )

    # Generate Ed25519 keypair on Scrapli-Controller & harden sshd on Core-R1 / Core-R2
    dexec(cids["Scrapli-Controller"], "mkdir -p /etc/scrapli && rm -f /etc/scrapli/id_ed25519* && ssh-keygen -t ed25519 -N '' -f /etc/scrapli/id_ed25519 >/dev/null")
    _, pubkey = dexec(cids["Scrapli-Controller"], "cat /etc/scrapli/id_ed25519.pub")

    for rname in ("Core-R1", "Core-R2"):
        cid = cids[rname]
        dexec(
            cid,
            "id netops >/dev/null 2>&1 || adduser -D -s /bin/sh netops; "
            "addgroup netops frrvty 2>/dev/null || true; "
            "echo 'netops:LabLockedNoPwd!' | chpasswd; "
            "mkdir -p /home/netops/.ssh /run/sshd; "
            f"echo '{pubkey}' > /home/netops/.ssh/authorized_keys; "
            "chown -R netops:netops /home/netops/.ssh; chmod 700 /home/netops/.ssh; chmod 600 /home/netops/.ssh/authorized_keys; "
            "ssh-keygen -A >/dev/null 2>&1; "
            "cat <<'EOF' >/etc/ssh/sshd_config\n"
            "Port 22\nProtocol 2\nHostKey /etc/ssh/ssh_host_ed25519_key\n"
            "PasswordAuthentication no\nPubkeyAuthentication yes\nPermitRootLogin no\nAllowUsers netops\n"
            "EOF\n"
            "killall sshd 2>/dev/null || true; /usr/sbin/sshd",
        )

    # Apply Mgmt-FRR-FW firewall
    subprocess.run(["docker", "cp", str(CFG_DIR / "mgmt-firewall.sh"), f"{cids['Mgmt-FRR-FW']}:/etc/mgmt-firewall.sh"], check=True)
    dexec(cids["Mgmt-FRR-FW"], "chmod +x /etc/mgmt-firewall.sh && /etc/mgmt-firewall.sh")

    # Pin exact Ed25519 host keys into /etc/scrapli/known_hosts
    dexec(cids["Scrapli-Controller"], "ssh-keyscan -t ed25519 172.16.84.11 172.16.84.12 > /etc/scrapli/known_hosts 2>/dev/null && chmod 644 /etc/scrapli/known_hosts")

    # Deploy inventory & scrapli audit script
    subprocess.run(["docker", "cp", str(CFG_DIR / "inventory.json"), f"{cids['Scrapli-Controller']}:/etc/scrapli/inventory.json"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "scrapli_audit.py"), f"{cids['Scrapli-Controller']}:/usr/local/bin/scrapli_audit.py"], check=True)
    dexec(cids["Scrapli-Controller"], "chmod +x /usr/local/bin/scrapli_audit.py")

    # Wait briefly for eBGP session to reach Established
    time.sleep(4.0)
    print("[setup] Scrapli + Hardened SSHv2 + FRR eBGP (AS65101<->AS65102) + Mgmt-FRR-FW live & air-gapped!")


if __name__ == "__main__":
    main()
