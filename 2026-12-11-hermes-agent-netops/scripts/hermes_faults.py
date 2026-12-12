#!/home/demo/multivendor-onboarding-lab/.venv/bin/python
"""Inject two distinct live Cisco IOSvL2 faults (for Hermes Session 1 vs Session 2 memory/skill proof)
and remediate cleanly via the audited NetBox + Ansible workflow."""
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
    ap = argparse.ArgumentParser(description="Two-scenario live NetOps fault injector for Hermes Agent")
    ap.add_argument("--break-trunk", action="store_true", help="Session 1 fault: prune VLAN 250 from trunk Gi0/1")
    ap.add_argument("--break-port", action="store_true", help="Session 2 fault: administratively shut down access port Gi0/3")
    ap.add_argument("--fix", action="store_true", help="Remediate cleanly via audited NetBox + Ansible playbook")
    args = ap.parse_args()

    cisco_pass = os.environ["CISCO_LAB_PASSWORD"]
    if args.break_trunk:
        print("[SESSION 1 FAULT] Pruning VLAN 250 from 802.1Q uplink trunk Gi0/1 on access-sw-01...")
        with ConnectHandler(device_type="cisco_ios", host="192.0.2.21", username="admin", password=cisco_pass, conn_timeout=20) as c:
            c.send_config_set(["interface GigabitEthernet0/1", "switchport trunk allowed vlan 100"])
            print(c.send_command("show interfaces trunk").strip())
        print("FAULT_1_ACTIVE: VLAN 250 pruned from trunk Gi0/1 (billing-app-01 :443 DOWN)")
    elif args.break_port:
        print("[SESSION 2 FAULT] Administratively shutting down access port Gi0/3 on access-sw-01...")
        with ConnectHandler(device_type="cisco_ios", host="192.0.2.21", username="admin", password=cisco_pass, conn_timeout=20) as c:
            c.send_config_set(["interface GigabitEthernet0/3", "shutdown"])
            print(c.send_command("show running-config interface GigabitEthernet0/3").strip())
        print("FAULT_2_ACTIVE: Access port Gi0/3 administratively shut down (billing-app-01 :443 DOWN)")
    elif args.fix:
        print("[APPROVED REMEDIATION] Running audited NetBox + Ansible playbook...")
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
