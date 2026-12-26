"""
PyInfra declarative 3-AS eBGP fabric deployment & drift-remediation playbook.
Applies deterministic Jinja2 FRR configs, prefix-list route-maps, kernel forwarding,
and applies changes idempotently (changed=0 on converged fabric).
"""
from pathlib import Path
from pyinfra import host
from pyinfra.operations import files, server

BASE_DIR = Path(__file__).resolve().parent

server.shell(
    name="Ensure IPv4 kernel forwarding is enabled",
    commands=["sysctl -w net.ipv4.ip_forward=1 >/dev/null"],
    _ignore_errors=False,
)

cfg_op = files.template(
    name="Render authoritative FRR eBGP config",
    src=str(BASE_DIR / "frr.conf.j2"),
    dest="/etc/frr/frr.conf",
    mode="640",
)

if cfg_op.changed:
    server.shell(
        name="Apply updated FRR eBGP configuration cleanly",
        commands=[
            "python3 /usr/lib/frr/frr-reload.py --reload /etc/frr/frr.conf || vtysh -f /etc/frr/frr.conf",
        ],
    )
