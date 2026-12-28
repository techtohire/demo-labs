#!/usr/bin/env python3
"""configs/fabric_fleet.py — Fabric 3.2.3 ThreadingGroup parallel FRR fleet audit, drift fix & SFTP archive."""
import hashlib
import json
import sys
from pathlib import Path
from fabric import ThreadingGroup

FLEET = {
    "172.16.67.11": {"name": "Core-FRR-R1", "loopback": "10.255.67.1/32"},
    "172.16.67.12": {"name": "Core-FRR-R2", "loopback": "10.255.67.2/32"},
}
KEY_FILE = "/etc/netauto/id_ed25519"
ROGUE_PREFIX = "ip route 203.0.113.0/24 blackhole"


def make_group() -> ThreadingGroup:
    return ThreadingGroup(
        *FLEET.keys(),
        user="root",
        connect_kwargs={"key_filename": KEY_FILE, "look_for_keys": False, "allow_agent": False},
    )


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "audit"
    grp = make_group()
    try:
        if action == "audit":
            res = grp.run('vtysh -c "show running-config"', hide=True)
            out = {}
            for conn, r in res.items():
                meta = FLEET[conn.host]
                drift = ROGUE_PREFIX in r.stdout
                out[meta["name"]] = {
                    "host": conn.host,
                    "status": "DRIFT" if drift else "COMPLIANT",
                    "rogue_route": drift,
                    "golden_lo": meta["loopback"] in r.stdout,
                }
            print(json.dumps(out))
        elif action == "remediate":
            grp.run(
                'vtysh -c "configure terminal" '
                '-c "no ip route 203.0.113.0/24 blackhole" '
                '-c "end" -c "write memory"',
                hide=True,
            )
            res = grp.run('vtysh -c "show running-config"', hide=True)
            out = {FLEET[c.host]["name"]: (ROGUE_PREFIX not in r.stdout) for c, r in res.items()}
            print(json.dumps({"remediated": all(out.values()), "routers": out}))
        elif action == "archive":
            grp.run('vtysh -c "show running-config" > /tmp/frr-running.conf', hide=True)
            sha_res = grp.run("sha256sum /tmp/frr-running.conf | awk '{print $1}'", hide=True)
            out_dir = Path("/var/backups/fabric-fleet")
            out_dir.mkdir(parents=True, exist_ok=True)
            summary = {}
            for conn, r in sha_res.items():
                name = FLEET[conn.host]["name"]
                local_file = out_dir / f"{name.lower()}.conf"
                conn.get("/tmp/frr-running.conf", local=str(local_file))
                local_sha = hashlib.sha256(local_file.read_bytes()).hexdigest()
                summary[name] = {"match": local_sha == r.stdout.strip(), "sha256": local_sha[:16], "bytes": local_file.stat().st_size}
            print(json.dumps({"all_matched": all(v["match"] for v in summary.values()), "backups": summary}))
    finally:
        grp.close()


if __name__ == "__main__":
    main()
