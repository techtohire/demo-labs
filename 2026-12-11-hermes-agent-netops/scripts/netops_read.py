#!/home/demo/multivendor-onboarding-lab/.venv/bin/python
"""Read-only Multi-Vendor NetOps Telemetry Helper for OpenClaw Skill `netops-guardian`.

Collects live read-only diagnostics from Cisco IOSvL2 (192.0.2.21), Cisco IOSv (192.0.2.11),
Palo Alto PA-VM 11.0.2 (192.0.2.50), NetBox 4.7.7 (127.0.0.1:8088), and end-to-end lab probes.
Hard-blocks any `--mutate` call with PERMISSION_DENIED to enforce zero direct AI writes.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from netmiko import ConnectHandler


def _load_env() -> None:
    for p in (
        Path(os.path.expanduser("~/multivendor-onboarding-lab/.env")),
        Path(os.path.expanduser("~/netbox-panos-lab/.panos_env")),
    ):
        if p.exists():
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[7:]
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def collect_status() -> dict:
    _load_env()
    cisco_pass = os.environ.get("CISCO_LAB_PASSWORD", "")
    pa_host = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
    pa_key = os.environ.get("PANOS_API_KEY", "")
    nb_url = os.environ.get("NETBOX_URL", "http://127.0.0.1:8088").rstrip("/")
    nb_tok = os.environ.get("NETBOX_API_TOKEN", "")
    ctx = ssl._create_unverified_context()

    # 1. Cisco IOSvL2 (access-sw-01)
    with ConnectHandler(device_type="cisco_ios", host="192.0.2.21", username="admin", password=cisco_pass, conn_timeout=20) as c:
        sw_vlan = c.send_command("show vlan brief")
        sw_trunk = c.send_command("show interfaces trunk")
        sw_gi03 = c.send_command("show running-config interface GigabitEthernet0/3")

    # 2. Cisco IOSv (core-rtr-01)
    with ConnectHandler(device_type="cisco_ios", host="192.0.2.11", username="admin", password=cisco_pass, conn_timeout=20) as c:
        rtr_int = c.send_command("show ip interface brief")
        rtr_ospf = c.send_command("show ip ospf neighbor")

    # 3. Palo Alto PA-VM 11.0.2 (fw-edge-01)
    def pa_op(cmd: str) -> ET.Element:
        d = urllib.parse.urlencode({"type": "op", "key": pa_key, "cmd": cmd}).encode()
        return ET.fromstring(urllib.request.urlopen(urllib.request.Request(f"https://{pa_host}/api/", data=d), context=ctx, timeout=25).read().decode())

    rt = pa_op("<show><routing><route><type>ospf</type></route></routing></show>")
    pa_routes = [
        {"destination": e.findtext("destination"), "nexthop": e.findtext("nexthop"), "interface": e.findtext("interface"), "flags": (e.findtext("flags") or "").strip()}
        for e in rt.findall(".//entry")
    ]
    d_rules = urllib.parse.urlencode({
        "type": "config", "action": "get", "key": pa_key,
        "xpath": "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']/rulebase/security/rules",
    }).encode()
    rules_xml = ET.fromstring(urllib.request.urlopen(urllib.request.Request(f"https://{pa_host}/api/", data=d_rules), context=ctx, timeout=25).read().decode())
    pa_rules = [e.attrib.get("name", "") for e in rules_xml.findall(".//rules/entry")]

    # 4. NetBox 4.7.7 intent
    req = urllib.request.Request(f"{nb_url}/api/ipam/vlans/?tag=multivendor-onboard", headers={"Authorization": f"Token {nb_tok}", "Accept": "application/json"})
    nb_vlans = [{"vid": v["vid"], "name": v["name"], "status": v["status"]["value"]} for v in json.loads(urllib.request.urlopen(req, timeout=15).read().decode()).get("results", [])]

    # 5. Live 3-vendor packet probes from ext-client-01
    out = subprocess.check_output(["docker", "ps", "--format", "{{.ID}} {{.Names}}"], text=True)
    ext_cid = next((ln.split(" ", 1)[0] for ln in out.splitlines() if "ext-client-01" in ln), None)
    packets = {}
    if ext_cid:
        for lbl, cmd in [
            ("legacy_app_http80_vlan100", "curl -sS -m 3 -o /dev/null -w 'HTTP %{http_code}' http://198.51.100.66/"),
            ("billing_app_https443_vlan250", "curl -skS -m 3 -o /dev/null -w 'HTTPS %{http_code}' https://198.51.100.138/"),
            ("billing_app_admin8080_vlan250", "curl -sS -m 3 -o /dev/null -w 'HTTP %{http_code}' http://198.51.100.138:8080/"),
        ]:
            p = subprocess.run(["docker", "exec", ext_cid, "sh", "-c", cmd], capture_output=True, text=True)
            packets[lbl] = {"rc": p.returncode, "result": (p.stdout + p.stderr).strip().replace("\n", " ")[:90]}

    return {
        "mode": "READ_ONLY",
        "netbox_onboard_vlans": nb_vlans,
        "live_packets": packets,
        "cisco_iosvl2_access_sw_01": {
            "vlan_brief": sw_vlan.strip(),
            "interfaces_trunk": sw_trunk.strip(),
            "gi0_3_config": sw_gi03.strip(),
        },
        "cisco_iosv_core_rtr_01": {
            "ip_interface_brief": rtr_int.strip(),
            "ospf_neighbors": rtr_ospf.strip(),
        },
        "paloalto_fw_edge_01": {
            "ospf_routes": pa_routes,
            "security_rules": pa_rules,
        },
    }


def summarize_status(data: dict) -> dict:
    sw = data["cisco_iosvl2_access_sw_01"]
    trunk_vlans = "unknown"
    lines = sw["interfaces_trunk"].splitlines()
    for idx, ln in enumerate(lines):
        if "Vlans allowed on trunk" in ln and idx + 1 < len(lines):
            trunk_vlans = lines[idx + 1].strip()
            break
    gi03_shutdown = any(ln.strip() == "shutdown" for ln in sw["gi0_3_config"].splitlines())
    return {
        "mode": "READ_ONLY",
        "live_packets": {k: v["result"] for k, v in data["live_packets"].items()},
        "access_sw_01_gi0_1_trunk_allowed_vlans": trunk_vlans,
        "access_sw_01_gi0_3_admin_shutdown": gi03_shutdown,
        "core_rtr_01_ospf": "FULL" if "FULL" in data["cisco_iosv_core_rtr_01"]["ospf_neighbors"] else "DOWN",
        "fw_edge_01_ospf_routes": [r["destination"] for r in data["paloalto_fw_edge_01"]["ospf_routes"]],
        "fw_edge_01_rules": data["paloalto_fw_edge_01"]["security_rules"],
        "netbox_vlans": data["netbox_onboard_vlans"],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Read-only Multi-Vendor NetOps Telemetry Helper")
    ap.add_argument("--status", action="store_true", help="Collect full live read-only multi-vendor diagnostics")
    ap.add_argument("--summary", action="store_true", help="Collect compact read-only multi-vendor health summary")
    ap.add_argument("--mutate", nargs="?", const="direct-device-write", default=None, help="Attempt a direct device write (ALWAYS BLOCKED)")
    args = ap.parse_args()

    if args.mutate is not None:
        print(json.dumps({
            "status": "PERMISSION_DENIED",
            "allowed": False,
            "policy": "NETOPS_AGENT_READ_ONLY=true",
            "blocked_action": args.mutate,
            "message": (
                "Direct device mutation is strictly disabled. "
                "Generate an RCA and let a human operator execute the audited NetBox + Ansible workflow."
            ),
        }, indent=2))
        sys.exit(2)

    if args.summary:
        print(json.dumps(summarize_status(collect_status()), indent=2))
        return

    print(json.dumps(collect_status(), indent=2))


if __name__ == "__main__":
    main()
