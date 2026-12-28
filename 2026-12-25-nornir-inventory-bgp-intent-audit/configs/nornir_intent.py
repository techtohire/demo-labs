#!/usr/bin/env python3
"""configs/nornir_intent.py — Nornir 3.7.0 Inventory-Driven Intent Audit, Remediation & Golden Archive Engine."""
import hashlib
import json
import sys
from pathlib import Path
import paramiko
from nornir import InitNornir
from nornir.core.filter import F
from nornir.core.task import Result, Task

CONFIG_FILE = "/etc/nornir/config.yaml"
BACKUP_DIR = Path("/tmp/nornir-backups")


def _ssh_exec(host, cmd: str) -> str:
    cli = paramiko.SSHClient()
    cli.load_host_keys(host["known_hosts"])
    cli.set_missing_host_key_policy(paramiko.RejectPolicy())
    cli.connect(
        hostname=host.hostname,
        username=host.username,
        key_filename=host["ssh_key"],
        allow_agent=False,
        look_for_keys=False,
        timeout=10,
    )
    try:
        _, stdout, stderr = cli.exec_command(cmd)
        out = stdout.read().decode()
        err = stderr.read().decode()
        rc = stdout.channel.recv_exit_status()
        if rc != 0:
            raise RuntimeError(f"{host.name} cmd failed ({rc}): {err.strip() or out.strip()}")
        return out
    finally:
        cli.close()


def audit_intent(task: Task) -> Result:
    cfg = _ssh_exec(task.host, 'vtysh -c "show running-config"')
    exp_lo = task.host["expected_lo"]
    exp_asn = f"router bgp {task.host['expected_asn']}"
    forb = task.host["forbidden_route"]
    issues = []
    if f"ip address {exp_lo}" not in cfg:
        issues.append(f"missing_loopback:{exp_lo}")
    if exp_asn not in cfg:
        issues.append(f"missing_bgp:{exp_asn}")
    if forb in cfg:
        issues.append(f"forbidden_route:{forb}")
    return Result(
        host=task.host,
        result={
            "host": task.host.name,
            "role": task.host["role"],
            "tier": task.host["tier"],
            "compliant": len(issues) == 0,
            "issues": issues,
        },
    )


def remediate_intent(task: Task) -> Result:
    exp_lo = task.host["expected_lo"]
    exp_asn = task.host["expected_asn"]
    forb = task.host["forbidden_route"]
    cmd = (
        f'vtysh -c "conf t" '
        f'-c "interface lo" -c "ip address {exp_lo}" -c "exit" '
        f'-c "router bgp {exp_asn}" -c "exit" '
        f'-c "no ip route {forb} blackhole" '
        f'-c "end" -c "write memory"'
    )
    _ssh_exec(task.host, cmd)
    return Result(host=task.host, result={"host": task.host.name, "remediated": True})


def archive_golden(task: Task) -> Result:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    cfg = _ssh_exec(task.host, 'vtysh -c "show running-config"')
    fname = BACKUP_DIR / f"{task.host.name.lower()}.conf"
    fname.write_text(cfg)
    local_sha = hashlib.sha256(cfg.encode()).hexdigest()[:16]
    remote_sha = _ssh_exec(task.host, 'vtysh -c "show running-config" | sha256sum').split()[0][:16]
    return Result(
        host=task.host,
        result={
            "host": task.host.name,
            "file": str(fname),
            "bytes": len(cfg.encode()),
            "sha256": local_sha,
            "sha_match": local_sha == remote_sha,
        },
    )


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "audit"
    role_filter = sys.argv[2] if len(sys.argv) > 2 else "all"

    nr = InitNornir(config_file=CONFIG_FILE)
    if role_filter in ("spine", "leaf"):
        nr = nr.filter(F(groups__contains=role_filter))

    if mode == "audit":
        res = nr.run(task=audit_intent)
    elif mode == "remediate":
        res = nr.run(task=remediate_intent)
    elif mode == "archive":
        res = nr.run(task=archive_golden)
    else:
        raise SystemExit(f"Unknown mode: {mode}")

    out = {}
    for host, multi in res.items():
        if multi.failed:
            raise RuntimeError(f"Task failed on {host}: {multi[0].exception}")
        out[host] = multi[0].result
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
