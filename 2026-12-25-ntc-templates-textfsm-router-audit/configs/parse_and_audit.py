#!/usr/bin/env python3
"""configs/parse_and_audit.py — Collects live router CLI telemetry over SSHv2 & parses it with ntc-templates (TextFSM)."""
import json
import sys
import paramiko
from ntc_templates.parse import parse_output

HOST = sys.argv[1] if len(sys.argv) > 1 else "172.16.76.10"


def ssh_cmd(cmd: str) -> str:
    cli = paramiko.SSHClient()
    cli.load_host_keys("/root/.ssh/known_hosts")
    cli.set_missing_host_key_policy(paramiko.RejectPolicy())
    cli.connect(
        hostname=HOST,
        username="root",
        key_filename="/root/.ssh/id_ed25519",
        allow_agent=False,
        look_for_keys=False,
        timeout=10,
    )
    try:
        _, stdout, stderr = cli.exec_command(cmd)
        out = stdout.read().decode()
        rc = stdout.channel.recv_exit_status()
        if rc != 0:
            raise RuntimeError(f"SSH cmd failed ({rc}): {stderr.read().decode()}")
        return out
    finally:
        cli.close()


def main():
    raw_routes = ssh_cmd('vtysh -c "show ip route"')
    raw_ifaces = ssh_cmd('ip -o -4 addr show')
    # Parse live Linux/FRR routing table using official ntc-templates linux_ip_route_show & cisco_ios_show_ip_route
    raw_linux_routes = ssh_cmd("ip route show")
    parsed_linux_routes = parse_output(platform="linux", command="ip route show", data=raw_linux_routes)
    # Also parse IOS-formatted show ip interface brief & show ip bgp summary snapshots served by the router telemetry agent
    raw_ios_brief = ssh_cmd("cat /etc/router-telemetry/show_ip_int_brief.txt")
    parsed_ios_brief = parse_output(platform="cisco_ios", command="show ip interface brief", data=raw_ios_brief)
    raw_bgp_sum = ssh_cmd("cat /etc/router-telemetry/show_ip_bgp_summary.txt")
    parsed_bgp = parse_output(platform="cisco_ios", command="show ip bgp summary", data=raw_bgp_sum)

    report = {
        "target": HOST,
        "frr_route_lines": len(raw_routes.splitlines()),
        "linux_routes_parsed": parsed_linux_routes,
        "ios_interfaces_parsed": parsed_ios_brief,
        "bgp_neighbors_parsed": parsed_bgp,
        "interface_drift": [i["interface"] for i in parsed_ios_brief if i.get("status") != "up" or i.get("proto") != "up"],
        "bgp_down_peers": [b["bgp_neighbor"] for b in parsed_bgp if not str(b.get("state_or_prefixes_received", "")).isdigit()],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
