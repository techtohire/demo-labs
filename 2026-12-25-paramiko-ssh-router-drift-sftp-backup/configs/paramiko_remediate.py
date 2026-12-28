#!/usr/bin/env python3
"""configs/paramiko_remediate.py — Paramiko SSHv2 strict host-key audit, drift remediation & SFTP backup."""
import hashlib
import json
import sys
from pathlib import Path
import paramiko

HOST = "172.16.63.10"
USER = "root"
KEY_PATH = "/etc/netauto/id_ed25519"
KNOWN_HOSTS = "/etc/netauto/known_hosts"
ROGUE_ROUTE = "ip route 198.51.100.0/24 blackhole"
GOLDEN_LO = "10.255.63.1/32"


def connect(known_hosts_path: str) -> paramiko.SSHClient:
    cli = paramiko.SSHClient()
    cli.load_host_keys(known_hosts_path)
    cli.set_missing_host_key_policy(paramiko.RejectPolicy())
    cli.connect(
        hostname=HOST,
        port=22,
        username=USER,
        key_filename=KEY_PATH,
        look_for_keys=False,
        allow_agent=False,
        timeout=8,
    )
    return cli


def run_cmd(cli: paramiko.SSHClient, cmd: str) -> tuple[int, str]:
    _, stdout, stderr = cli.exec_command(cmd, timeout=10)
    rc = stdout.channel.recv_exit_status()
    out = (stdout.read() + stderr.read()).decode("utf-8", errors="replace").strip()
    return rc, out


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "audit"
    if action == "test_reject":
        empty_kh = "/tmp/empty_known_hosts"
        Path(empty_kh).write_text("")
        try:
            connect(empty_kh)
            print(json.dumps({"rejected": False}))
            sys.exit(1)
        except paramiko.SSHException as exc:
            print(json.dumps({"rejected": True, "error": str(exc)}))
            return

    cli = connect(KNOWN_HOSTS)
    try:
        if action == "audit":
            _, cfg = run_cmd(cli, 'vtysh -c "show running-config"')
            drift = ROGUE_ROUTE in cfg
            has_lo = GOLDEN_LO in cfg
            print(json.dumps({"status": "DRIFT_DETECTED" if drift else "COMPLIANT", "rogue_route": drift, "golden_lo": has_lo}))
        elif action == "remediate":
            run_cmd(
                cli,
                'vtysh -c "configure terminal" '
                '-c "no ip route 198.51.100.0/24 blackhole" '
                '-c "interface lo" -c "ip address 10.255.63.1/32" '
                '-c "end" -c "write memory"',
            )
            _, cfg = run_cmd(cli, 'vtysh -c "show running-config"')
            print(json.dumps({"remediated": ROGUE_ROUTE not in cfg and GOLDEN_LO in cfg}))
        elif action == "sftp_backup":
            run_cmd(cli, 'vtysh -c "show running-config" > /tmp/core-frr-r1-running.conf')
            _, remote_sha = run_cmd(cli, "sha256sum /tmp/core-frr-r1-running.conf | awk '{print $1}'")
            local_dir = Path("/var/backups/netauto")
            local_dir.mkdir(parents=True, exist_ok=True)
            local_path = local_dir / "core-frr-r1-golden.conf"
            sftp = cli.open_sftp()
            sftp.get("/tmp/core-frr-r1-running.conf", str(local_path))
            sftp.close()
            local_sha = hashlib.sha256(local_path.read_bytes()).hexdigest()
            print(json.dumps({"match": remote_sha == local_sha, "sha256": local_sha, "bytes": local_path.stat().st_size}))
    finally:
        cli.close()


if __name__ == "__main__":
    main()
