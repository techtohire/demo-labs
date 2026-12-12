#!/home/demo/multivendor-onboarding-lab/.venv/bin/python
"""Inject or remediate a real multi-vendor L2 trunk outage for OpenClaw autonomous triage."""
from __future__ import annotations

import argparse
import os
import subprocess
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


def main() -> None:
    _load_env()
    ap = argparse.ArgumentParser(description="Inject/remediate realistic L2 trunk VLAN 250 fault")
    ap.add_argument("--break", dest="do_break", action="store_true", help="Prune VLAN 250 from trunk Gi0/1 on access-sw-01")
    ap.add_argument("--fix", action="store_true", help="Remediate cleanly via NetBox + Ansible playbook")
    args = ap.parse_args()

    if args.do_break:
        cisco_pass = os.environ["CISCO_LAB_PASSWORD"]
        print("[FAULT INJECTION] Removing VLAN 250 from 802.1Q uplink trunk Gi0/1 on access-sw-01 (Cisco IOSvL2)...")
        with ConnectHandler(device_type="cisco_ios", host="192.0.2.21", username="admin", password=cisco_pass, conn_timeout=20) as c:
            c.send_config_set([
                "interface GigabitEthernet0/1",
                "switchport trunk allowed vlan 100",
            ])
            print(c.send_command("show interfaces trunk"))
        print("FAULT_ACTIVE: VLAN 250 pruned from Gi0/1 trunk (OSPF + PA-VM still look green, but billing-app-01 :443 is DOWN!)")
    elif args.fix:
        print("[APPROVED REMEDIATION] Running audited NetBox + Ansible workflow to restore trunk Gi0/1...")
        mv_dir = Path(os.path.expanduser("~/multivendor-onboarding-lab"))
        subprocess.run(
            [
                str(mv_dir / ".venv/bin/ansible-playbook"),
                "playbooks/site_onboard_app.yml",
                "-e",
                f"ansible_python_interpreter={mv_dir / '.venv/bin/python'}",
            ],
            cwd=str(mv_dir),
            check=True,
        )
        print("FAULT_REMEDIATED")
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
