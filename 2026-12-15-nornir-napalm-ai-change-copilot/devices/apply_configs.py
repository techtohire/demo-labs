#!/usr/bin/env python3
"""
Idempotent baseline configuration pusher & verifier for the Nornir + NAPALM lab.

Applies real baseline configs to:
  - vyos-r1 (10.10.0.11): OSPF Area 0 + eBGP AS 65001 <-> frr-r3 (10.13.0.2)
  - vyos-r2 (10.10.0.12): OSPF Area 0 + eBGP AS 65002 <-> frr-r4 (10.24.0.2)
  - frr-r3  (10.10.0.13): eBGP AS 65003 <-> vyos-r1 (10.13.0.1); 10.23.0.1 absent
  - frr-r4  (10.10.0.14): eBGP AS 65004 <-> vyos-r2 (10.24.0.1) & vyos-r1 (10.14.0.1 ready)

Also resets routers cleanly back to baseline between demo/test runs.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shlex
import sys
import time
from pathlib import Path
from typing import Any

import paramiko

SCRIPT_DIR = Path(__file__).resolve().parent

DEFAULT_VYOS_USER = os.environ.get("VYOS_USER", "vyos")
DEFAULT_FRR_USER = os.environ.get("FRR_USER", "netops")
DEFAULT_PASSWORD = os.environ.get("LAB_DEVICE_PASSWORD", "CHANGE-ME-lab-password")

VYOS_DEVICES = {
    "vyos-r1": {
        "host": "10.10.0.11",
        "cfg_file": SCRIPT_DIR / "vyos-r1.cfg",
        "expected_ospf_neighbor": "10.255.0.2",
        "expected_bgp_up": ["10.13.0.2"],
        "expected_bgp_absent": ["10.14.0.2"],
        "ping_targets": ["10.255.0.2", "10.13.0.2", "198.51.100.1", "10.14.0.2"],
    },
    "vyos-r2": {
        "host": "10.10.0.12",
        "cfg_file": SCRIPT_DIR / "vyos-r2.cfg",
        "expected_ospf_neighbor": "10.255.0.1",
        "expected_bgp_up": ["10.24.0.2"],
        "expected_bgp_absent": ["10.23.0.2"],
        "ping_targets": ["10.255.0.1", "10.24.0.2", "203.0.113.1", "10.23.0.2"],
    },
}

FRR_DEVICES = {
    "frr-r3": {
        "host": "10.10.0.13",
        "conf_file": SCRIPT_DIR / "frr-r3.conf",
        "hostname": "frr-r3",
        "mgmt_ip": "10.10.0.13",
        "loopback_ip": "10.255.0.3/32",
        "dummy_ip": "198.51.100.1/24",
        # Ordered by data adapter index after mgmt interface: [adapter1, adapter2]
        "data_ips": ["10.13.0.2/30", "10.23.0.2/30"],
    },
    "frr-r4": {
        "host": "10.10.0.14",
        "conf_file": SCRIPT_DIR / "frr-r4.conf",
        "hostname": "frr-r4",
        "mgmt_ip": "10.10.0.14",
        "loopback_ip": "10.255.0.4/32",
        "dummy_ip": "203.0.113.1/24",
        # Ordered by data adapter index after mgmt interface: [adapter1, adapter2]
        "data_ips": ["10.24.0.2/30", "10.14.0.2/30"],
    },
}


def ssh_connect(host: str, username: str, password: str, timeout: int = 15) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=host,
        username=username,
        password=password,
        timeout=timeout,
        allow_agent=False,
        look_for_keys=True,
    )
    return client


def ssh_exec(
    client: paramiko.SSHClient,
    command: str,
    timeout: int = 60,
    stdin_data: str | None = None,
) -> tuple[int, str, str]:
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    if stdin_data is not None:
        stdin.write(stdin_data)
        stdin.flush()
        stdin.channel.shutdown_write()
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    return exit_code, out, err


def parse_vyos_cfg(path: Path) -> list[str]:
    commands: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        commands.append(line)
    return commands


def apply_vyos(name: str, spec: dict[str, Any], username: str, password: str) -> None:
    host = spec["host"]
    set_cmds = parse_vyos_cfg(spec["cfg_file"])
    print(f"[{name}] Connecting to {host} as {username}...")
    client = ssh_connect(host, username, password)
    try:
        # Disable GNU Readline bracketed-paste escape sequences (\x1b[?2004l/h)
        # on VyOS 1.5 rolling so napalm-vyos / Netmiko receive clean CLI output.
        ssh_exec(
            client,
            "grep -q 'enable-bracketed-paste' ~/.inputrc 2>/dev/null || "
            "echo 'set enable-bracketed-paste off' >> ~/.inputrc",
            timeout=15,
        )
        # Build a vbash configuration script that resets protocols/dummy cleanly
        # in one candidate transaction before commit & save (minimal diff, no flap
        # on unchanged baseline peers).
        lines = [
            "#!/bin/vbash",
            "source /opt/vyatta/etc/functions/script-template",
            "configure",
            "delete interfaces ethernet eth0 disable 2>/dev/null || true",
            "delete interfaces dummy dum0 2>/dev/null || true",
            "delete protocols bgp 2>/dev/null || true",
            "delete protocols ospf 2>/dev/null || true",
        ]
        for cmd in set_cmds:
            lines.append(f'{cmd} || {{ echo "FAILED_CMD: {cmd}" >&2; discard; exit; builtin exit 1; }}')
        lines.extend([
            "compare || true",
            "commit || { echo 'COMMIT_FAILED' >&2; discard; exit; builtin exit 1; }",
            "save || { echo 'SAVE_FAILED' >&2; exit; builtin exit 1; }",
            "exit",
        ])
        script_body = "\n".join(lines) + "\n"
        b64 = base64.b64encode(script_body.encode("utf-8")).decode("ascii")
        remote_cmd = (
            f"echo {shlex.quote(b64)} | base64 -d > /tmp/apply_baseline.sh && "
            f"chmod +x /tmp/apply_baseline.sh && "
            f"/bin/vbash /tmp/apply_baseline.sh; "
            f"rc=$?; rm -f /tmp/apply_baseline.sh; exit $rc"
        )
        rc, out, err = ssh_exec(client, remote_cmd, timeout=90)
        if out.strip():
            for line in out.strip().splitlines():
                print(f"  [{name}] {line}")
        if rc != 0:
            raise RuntimeError(f"[{name}] VyOS apply failed (rc={rc}): {err.strip()}")
        print(f"[{name}] Baseline VyOS configuration committed and saved.")
    finally:
        client.close()


def apply_frr(name: str, spec: dict[str, Any], username: str, password: str) -> None:
    host = spec["host"]
    conf_text = spec["conf_file"].read_text(encoding="utf-8")
    conf_b64 = base64.b64encode(conf_text.encode("utf-8")).decode("ascii")

    # Persistent interface setup script that detects the two non-mgmt ethernet
    # interfaces in kernel index order (handles both eth0/eth1/eth2 and ens3/ens4/ens5).
    iface_script = f"""#!/usr/bin/env bash
set -euo pipefail

MGMT_IP="{spec['mgmt_ip']}"
DATA_IP_1="{spec['data_ips'][0]}"
DATA_IP_2="{spec['data_ips'][1]}"
LO_IP="{spec['loopback_ip']}"
DUM_IP="{spec['dummy_ip']}"

# Detect non-loopback, non-dummy ethernet interfaces in ifindex order
mapfile -t ETH_IFACES < <(
  for p in /sys/class/net/*; do
    dev=$(basename "$p")
    case "$dev" in
      lo|dum*|docker*|virbr*|veth*|br-*|ovs*) continue ;;
    esac
    if [ -e "$p/device" ]; then
      idx=$(cat "$p/ifindex")
      printf "%05d %s\\n" "$idx" "$dev"
    fi
  done | sort -n | awk '{{print $2}}'
)

MGMT_IF=$(ip -o -4 addr show | awk -v ip="$MGMT_IP/" '!found && index($4, ip)==1 {{print $2; found=1}}')
DATA_IFACES=()
for dev in "${{ETH_IFACES[@]}}"; do
  if [ "$dev" != "$MGMT_IF" ]; then
    DATA_IFACES+=("$dev")
  fi
done

if [ "${{#DATA_IFACES[@]}}" -lt 2 ]; then
  echo "ERROR: Expected at least 2 data interfaces besides $MGMT_IF; found: ${{DATA_IFACES[*]}}" >&2
  exit 1
fi

IF1="${{DATA_IFACES[0]}}"
IF2="${{DATA_IFACES[1]}}"
echo "Detected interfaces on $(hostname): mgmt=$MGMT_IF data1=$IF1 data2=$IF2"

ip link set "$IF1" up
ip addr replace "$DATA_IP_1" dev "$IF1"

ip link set "$IF2" up
ip addr replace "$DATA_IP_2" dev "$IF2"

ip addr replace "$LO_IP" dev lo

if ! ip link show dum0 >/dev/null 2>&1; then
  ip link add dum0 type dummy
fi
ip link set dum0 up
ip addr replace "$DUM_IP" dev dum0
"""
    iface_b64 = base64.b64encode(iface_script.encode("utf-8")).decode("ascii")

    systemd_unit = """[Unit]
Description=Configure lab router interfaces before FRR
After=network-online.target
Before=frr.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/frr-lab-ifaces.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
"""
    unit_b64 = base64.b64encode(systemd_unit.encode("utf-8")).decode("ascii")

    setup_script = f"""#!/usr/bin/env bash
set -euo pipefail

hostnamectl set-hostname "{spec['hostname']}" 2>/dev/null || hostname "{spec['hostname']}"

echo 'net.ipv4.ip_forward=1' > /etc/sysctl.d/99-frr-lab.conf
sysctl -q -p /etc/sysctl.d/99-frr-lab.conf

echo {shlex.quote(iface_b64)} | base64 -d > /usr/local/sbin/frr-lab-ifaces.sh
chmod 0755 /usr/local/sbin/frr-lab-ifaces.sh
/usr/local/sbin/frr-lab-ifaces.sh

echo {shlex.quote(unit_b64)} | base64 -d > /etc/systemd/system/frr-lab-ifaces.service
systemctl daemon-reload
systemctl enable frr-lab-ifaces.service >/dev/null 2>&1 || true

if [ -f /etc/frr/daemons ]; then
  sed -i -E 's/^bgpd=.*/bgpd=yes/' /etc/frr/daemons
  sed -i -E 's/^zebra=.*/zebra=yes/' /etc/frr/daemons
fi

echo {shlex.quote(conf_b64)} | base64 -d > /etc/frr/frr.conf
chown frr:frr /etc/frr/frr.conf
chmod 0640 /etc/frr/frr.conf

systemctl enable frr >/dev/null 2>&1 || true
systemctl restart frr
"""
    setup_b64 = base64.b64encode(setup_script.encode("utf-8")).decode("ascii")

    print(f"[{name}] Connecting to {host} as {username}...")
    client = ssh_connect(host, username, password)
    try:
        # Test passwordless sudo first; fall back to sudo -S with password if needed.
        rc_nopw, _, _ = ssh_exec(client, "sudo -n true", timeout=10)
        if rc_nopw == 0:
            cmd = f"echo {shlex.quote(setup_b64)} | base64 -d | sudo -n bash -s"
            rc, out, err = ssh_exec(client, cmd, timeout=60)
        else:
            cmd = f"echo {shlex.quote(setup_b64)} | base64 -d > /tmp/frr_setup.sh && sudo -S -p '' bash /tmp/frr_setup.sh; rc=$?; rm -f /tmp/frr_setup.sh; exit $rc"
            rc, out, err = ssh_exec(client, cmd, timeout=60, stdin_data=f"{password}\n")

        if out.strip():
            for line in out.strip().splitlines():
                print(f"  [{name}] {line}")
        if rc != 0:
            raise RuntimeError(f"[{name}] FRR apply failed (rc={rc}): {err.strip()}")
        print(f"[{name}] FRR interfaces and BGP configuration applied.")
    finally:
        client.close()


def run_vyos_op(client: paramiko.SSHClient, op_cmd: str, timeout: int = 30) -> tuple[int, str, str]:
    wrapped = f"/opt/vyatta/bin/vyatta-op-cmd-wrapper {op_cmd}"
    return ssh_exec(client, wrapped, timeout=timeout)


def check_vyos_state(
    name: str,
    spec: dict[str, Any],
    username: str,
    password: str,
) -> tuple[bool, dict[str, Any]]:
    details: dict[str, Any] = {
        "ospf_ok": False,
        "bgp_ok": False,
        "pings": {},
        "ospf_raw": "",
        "bgp_peers": {},
    }
    client = ssh_connect(spec["host"], username, password)
    try:
        # OSPF neighbor check
        _, ospf_out, _ = run_vyos_op(client, "show ip ospf neighbor")
        details["ospf_raw"] = ospf_out.strip()
        exp_ospf = spec["expected_ospf_neighbor"]
        details["ospf_ok"] = (exp_ospf in ospf_out) and ("Full" in ospf_out)

        # BGP summary check via vtysh JSON (most reliable across VyOS 1.4/1.5)
        rc_j, bgp_json_raw, _ = ssh_exec(
            client, "sudo vtysh -c 'show bgp ipv4 unicast summary json' 2>/dev/null || vtysh -c 'show bgp ipv4 unicast summary json'"
        )
        peers_state: dict[str, str] = {}
        if rc_j == 0 and bgp_json_raw.strip().startswith("{"):
            data = json.loads(bgp_json_raw)
            peers = data.get("peers", {})
            for peer_ip, pinfo in peers.items():
                peers_state[peer_ip] = str(pinfo.get("state", "Unknown"))
        else:
            # Fallback to VyOS operational command
            _, bgp_txt, _ = run_vyos_op(client, "show bgp summary")
            for line in bgp_txt.splitlines():
                parts = line.split()
                if len(parts) >= 10 and parts[0].count(".") == 3:
                    state_field = parts[9]
                    peers_state[parts[0]] = "Established" if state_field.isdigit() else state_field

        details["bgp_peers"] = peers_state
        up_ok = all(peers_state.get(p) == "Established" for p in spec["expected_bgp_up"])
        absent_ok = all(p not in peers_state for p in spec["expected_bgp_absent"])
        details["bgp_ok"] = up_ok and absent_ok

        # Ping checks
        all_pings_ok = True
        for target in spec["ping_targets"]:
            rc_p, _, _ = ssh_exec(client, f"ping -c 2 -W 2 {shlex.quote(target)} >/dev/null 2>&1")
            ok = rc_p == 0
            details["pings"][target] = ok
            if not ok:
                all_pings_ok = False

        overall = details["ospf_ok"] and details["bgp_ok"] and all_pings_ok
        return overall, details
    finally:
        client.close()


def verify_all(vyos_user: str, password: str, timeout: int) -> bool:
    deadline = time.time() + timeout
    attempt = 0
    last_results: dict[str, dict[str, Any]] = {}

    while True:
        attempt += 1
        all_ok = True
        for name, spec in VYOS_DEVICES.items():
            ok, details = check_vyos_state(name, spec, vyos_user, password)
            last_results[name] = details
            if not ok:
                all_ok = False
        if all_ok:
            break
        if time.time() >= deadline:
            break
        print(f"[verify] Attempt {attempt}: waiting for OSPF/BGP convergence...")
        time.sleep(3)

    print("\n=== Baseline Routing & Reachability Verification ===")
    final_ok = True
    for name, details in last_results.items():
        pings_ok = all(details["pings"].values()) if details["pings"] else False
        node_ok = details["ospf_ok"] and details["bgp_ok"] and pings_ok
        if not node_ok:
            final_ok = False
        print(f"- {name}: {'PASS' if node_ok else 'FAIL'}")
        print(f"    OSPF Full : {details['ospf_ok']}")
        print(f"    BGP Peers : {details['bgp_peers']} (ok={details['bgp_ok']})")
        print(f"    Pings     : {details['pings']}")
    return final_ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply & verify baseline VyOS + FRR lab configs.")
    parser.add_argument("--vyos-only", action="store_true", help="Only apply VyOS configs")
    parser.add_argument("--frr-only", action="store_true", help="Only apply FRR configs")
    parser.add_argument("--verify-only", action="store_true", help="Skip config push, only verify")
    parser.add_argument("--vyos-user", default=DEFAULT_VYOS_USER)
    parser.add_argument("--frr-user", default=DEFAULT_FRR_USER)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--timeout", type=int, default=60, help="Convergence wait timeout (seconds)")
    args = parser.parse_args()

    if not args.verify_only:
        if not args.vyos_only:
            for name, spec in FRR_DEVICES.items():
                apply_frr(name, spec, args.frr_user, args.password)
        if not args.frr_only:
            for name, spec in VYOS_DEVICES.items():
                apply_vyos(name, spec, args.vyos_user, args.password)

    ok = verify_all(args.vyos_user, args.password, args.timeout)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
