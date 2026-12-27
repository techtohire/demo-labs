#!/usr/bin/env python3
"""
Nornir v3.7.0 Concurrent Multi-Vendor Automation Engine
Supports: provision | backup | audit | inject-drift | remediate | ospf-check
Manages Cisco IOSv 15.9, Arista cEOS 4.37, and FRRouting concurrently via threaded runner!
"""
import argparse
import base64
import json
import subprocess
import sys
import time
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
from nornir import InitNornir
from nornir.core.task import Result, Task
from nornir_netmiko.tasks import netmiko_send_command, netmiko_send_config

BASE = Path("/opt/nornir-lab")
TMPL_ENV = Environment(loader=FileSystemLoader(str(BASE / "templates")))
BACKUP_DIR = BASE / "git-backups"


def render_cfg(host) -> str:
    group_name = host.groups[0].name
    tmpl = TMPL_ENV.get_template(f"{group_name}.j2")
    return tmpl.render(host=host).strip()


def task_provision(task: Task) -> Result:
    cfg = render_cfg(task.host)
    if task.host.platform == "linux":
        b64 = base64.b64encode((cfg + "\n").encode()).decode()
        cmd = (
            f"echo '{b64}' | base64 -d | sudo tee /etc/frr/frr.conf >/dev/null && "
            f"sudo vtysh -f /etc/frr/frr.conf >/dev/null 2>&1 || true && "
            f"sudo ip addr replace {task.host.data['loopback_ip']} dev lo && "
            f"sudo ip addr replace {task.host.data['transit_cidr']} dev {task.host.data['transit_if']} && "
            f"sudo ip link set {task.host.data['transit_if']} up && "
            f"echo FRR_PROVISIONED_OK"
        )
        r = task.run(task=netmiko_send_command, command_string=cmd, read_timeout=30, cmd_verify=False)
        return Result(host=task.host, result=r.result, changed=True)
    else:
        lines = [l for l in cfg.splitlines() if l.strip() and not l.strip().startswith("!")]
        r = task.run(task=netmiko_send_config, config_commands=lines, read_timeout=45)
        return Result(host=task.host, result=r.result, changed=True)


def task_backup(task: Task) -> Result:
    if task.host.platform == "linux":
        r = task.run(task=netmiko_send_command, command_string="sudo vtysh -c 'show running-config'", read_timeout=30)
    else:
        r = task.run(task=netmiko_send_command, command_string="show running-config", enable=True, read_timeout=30)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    out_file = BACKUP_DIR / f"{task.host.name}.cfg"
    out_file.write_text(r.result.strip() + "\n")
    return Result(host=task.host, result=f"backed_up:{len(r.result)}B")


def task_ospf_check(task: Task) -> Result:
    if task.host.platform == "linux":
        cmd = "sudo vtysh -c 'show ip ospf neighbor' && echo '---ROUTES---' && sudo vtysh -c 'show ip route ospf'"
    else:
        cmd = "show ip ospf neighbor"
    r = task.run(task=netmiko_send_command, command_string=cmd, read_timeout=25)
    return Result(host=task.host, result=r.result.strip())


def task_audit(task: Task) -> Result:
    if task.host.platform == "linux":
        r = task.run(task=netmiko_send_command, command_string="sudo vtysh -c 'show running-config'", read_timeout=25)
    else:
        r = task.run(task=netmiko_send_command, command_string="show running-config", enable=True, read_timeout=30)
    cfg = r.result
    findings = []
    if "192.0.2.99" in cfg:
        findings.append("ROGUE_ROUTE_OR_NTP_192.0.2.99")
    if "Loopback99" in cfg or "ROGUE-DRIFT" in cfg:
        findings.append("ROGUE_INTERFACE_LOOPBACK99")
    if task.host.platform in ("cisco_ios", "arista_eos"):
        if f"ntp server {task.host.data['golden_ntp']}" not in cfg:
            findings.append(f"MISSING_GOLDEN_NTP_{task.host.data['golden_ntp']}")
    return Result(host=task.host, result={"compliant": len(findings) == 0, "findings": findings})


def task_inject_drift(task: Task) -> Result:
    if task.host.platform == "cisco_ios":
        cmds = ["ip route 192.0.2.99 255.255.255.255 Null0", "ntp server 192.0.2.99"]
        r = task.run(task=netmiko_send_config, config_commands=cmds, read_timeout=30)
        return Result(host=task.host, result="injected_iosv_drift", changed=True)
    elif task.host.platform == "arista_eos":
        cmds = ["interface Loopback99", "description ROGUE-DRIFT-INJECTED", "ip address 192.0.2.99/32"]
        r = task.run(task=netmiko_send_config, config_commands=cmds, read_timeout=30)
        return Result(host=task.host, result="injected_ceos_drift", changed=True)
    return Result(host=task.host, result="skipped_frr", changed=False)


def task_remediate(task: Task) -> Result:
    if task.host.platform == "cisco_ios":
        cmds = ["no ip route 192.0.2.99 255.255.255.255 Null0", "no ntp server 192.0.2.99", f"ntp server {task.host.data['golden_ntp']}"]
        task.run(task=netmiko_send_config, config_commands=cmds, read_timeout=30)
        return Result(host=task.host, result="remediated_iosv", changed=True)
    elif task.host.platform == "arista_eos":
        cmds = ["no interface Loopback99", f"ntp server {task.host.data['golden_ntp']}"]
        task.run(task=netmiko_send_config, config_commands=cmds, read_timeout=30)
        return Result(host=task.host, result="remediated_ceos", changed=True)
    return Result(host=task.host, result="clean_frr", changed=False)


def commit_git(msg: str) -> str:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not (BACKUP_DIR / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=BACKUP_DIR, check=True)
        subprocess.run(["git", "config", "user.email", "nornir@corp.example"], cwd=BACKUP_DIR, check=True)
        subprocess.run(["git", "config", "user.name", "Nornir Automation"], cwd=BACKUP_DIR, check=True)
    subprocess.run(["git", "add", "."], cwd=BACKUP_DIR, check=True)
    status = subprocess.run(["git", "status", "--porcelain"], cwd=BACKUP_DIR, capture_output=True, text=True).stdout.strip()
    if status:
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=BACKUP_DIR, check=True)
    log = subprocess.run(["git", "log", "--oneline", "-n", "5"], cwd=BACKUP_DIR, capture_output=True, text=True).stdout.strip()
    return log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["provision", "backup", "ospf-check", "audit", "inject-drift", "remediate"])
    ap.add_argument("--commit-msg", default="Nornir automated multi-vendor backup")
    args = ap.parse_args()

    t0 = time.time()
    nr = InitNornir(config_file=str(BASE / "config.yaml"))
    fn_map = {
        "provision": task_provision,
        "backup": task_backup,
        "ospf-check": task_ospf_check,
        "audit": task_audit,
        "inject-drift": task_inject_drift,
        "remediate": task_remediate,
    }
    res = nr.run(task=fn_map[args.action])
    elapsed = round(time.time() - t0, 2)

    out = {"action": args.action, "elapsed_sec": elapsed, "failed_hosts": list(res.failed_hosts.keys()), "hosts": {}}
    for h, mr in res.items():
        out["hosts"][h] = {"failed": mr.failed, "result": mr.result if not mr.failed else str(mr.exception)}
    if args.action == "backup" and not res.failed_hosts:
        out["git_log"] = commit_git(args.commit_msg)
    print(json.dumps(out, indent=2))
    sys.exit(1 if res.failed_hosts else 0)


if __name__ == "__main__":
    main()
