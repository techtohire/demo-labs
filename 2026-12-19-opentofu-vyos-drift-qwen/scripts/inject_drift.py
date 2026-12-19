#!/usr/bin/env python3
"""Simulate an out-of-band manual CLI change on vyos-edge that bypasses Git & OpenTofu."""
import os, time, pexpect

VYOS_HOST = os.environ.get("VYOS_HOST", "192.168.122.101")
VYOS_USER = os.environ.get("VYOS_USER", "vyos")
VYOS_PASS = os.environ.get("VYOS_LAB_PASSWORD", "NetOpsLab2026!")

DRIFT_CMDS = [
    "set policy prefix-list PL-PEER-IN rule 10 prefix 198.51.0.0/16",
    "set policy prefix-list PL-PEER-IN rule 20 action deny",
    "set protocols static route 192.0.2.0/24 description 'TEMP-MANUAL-HOTFIX-OPS'",
    "set interfaces dummy dum0 description 'manual-override-by-oncall'",
]

def inject():
    c = pexpect.spawn(
        f"ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null {VYOS_USER}@{VYOS_HOST}",
        encoding="utf-8", timeout=25,
    )
    c.expect("password:")
    c.sendline(VYOS_PASS)
    c.expect(r":~\$")
    c.sendline("configure")
    c.expect(r"# ")
    for cmd in DRIFT_CMDS:
        c.sendline(cmd)
        c.expect(r"# ", timeout=20)
    c.sendline("commit")
    c.expect(r"# ", timeout=30)
    c.sendline("save")
    c.expect(r"# ", timeout=30)
    c.sendline("exit")
    c.expect(r":~\$", timeout=20)
    c.sendline("reset ip bgp 10.10.12.2 soft in")
    c.expect(r":~\$", timeout=20)
    c.sendline("exit")
    c.close()
    time.sleep(2)
    print("Injected 4 out-of-band CLI changes across 3 resources on vyos-edge (and soft-reset eBGP inbound).")

if __name__ == "__main__":
    inject()
