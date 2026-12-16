#!/usr/bin/env python3
"""
Push baseline routing and firewall configurations to vyos-r1, frr-core, and vyos-r2.

Designed to run from the `sensor` node (10.20.0.50) using only the Python 3
standard library (no third-party packages required so it can run immediately
after topology boot without waiting for a Python venv).

Order of operations:
1. vyos-r1 (10.20.0.1) via SSH password auth (user `vyos`)
2. frr-core (10.12.0.2) via SSH key auth (user `netops`)
3. vyos-r2 (10.23.0.2) via direct SSH if reachable, else SSH ProxyJump through frr-core
4. Verify OSPF FULL, eBGP Established, and end-to-end routing to 198.51.100.0/24
"""

import argparse
import os
import pty
import select
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple


SCRIPT_DIR = Path(__file__).resolve().parent
LAB_PASSWORD = os.environ.get(
    "LAB_DEVICE_PASSWORD",
    os.environ.get("VYOS_LAB_PASSWORD", "ChangeMe-Lab-Passw0rd"),
)
SSH_COMMON_OPTS = [
    "-o", "StrictHostKeyChecking=no",
    "-o", "UserKnownHostsFile=/dev/null",
    "-o", "LogLevel=ERROR",
    "-o", "ConnectTimeout=10",
]


def load_vyos_set_commands(path: Path) -> List[str]:
    cmds: List[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cmds.append(line)
    return cmds


def run_ssh_pty_password(
    host: str,
    user: str,
    password: str,
    remote_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 120,
) -> Tuple[int, str]:
    """Run an SSH command authenticating via password using a controlling PTY."""
    cmd = [
        "ssh",
        *SSH_COMMON_OPTS,
        "-o", "PreferredAuthentications=publickey,password,keyboard-interactive",
        "-o", "NumberOfPasswordPrompts=1",
    ]
    if jump_host:
        proxy_cmd = (
            f"ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "
            f"-o LogLevel=ERROR -o BatchMode=yes -W %h:%p {jump_host}"
        )
        cmd.extend(["-o", f"ProxyCommand={proxy_cmd}"])
    cmd.extend([f"{user}@{host}", remote_cmd])

    # pty.fork() creates a new session and sets the slave PTY as controlling /dev/tty,
    # which OpenSSH requires for password prompts.
    pid, master_fd = pty.fork()
    if pid == 0:
        os.execvp(cmd[0], cmd)
        os._exit(127)

    buf = bytearray()
    sent_pw = False
    deadline = time.time() + timeout
    rc = -1

    try:
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                try:
                    os.kill(pid, 9)
                except OSError:
                    pass
                raise TimeoutError(f"SSH command to {user}@{host} timed out after {timeout}s")

            rlist, _, _ = select.select([master_fd], [], [], min(0.5, remaining))
            if rlist:
                try:
                    chunk = os.read(master_fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf.extend(chunk)
                lower_tail = buf[-512:].decode("utf-8", errors="ignore").lower()
                if not sent_pw and ("password:" in lower_tail):
                    time.sleep(0.15)
                    os.write(master_fd, (password + "\n").encode("utf-8"))
                    sent_pw = True
            else:
                done_pid, status = os.waitpid(pid, os.WNOHANG)
                if done_pid == pid:
                    rc = os.waitstatus_to_exitcode(status)
                    while True:
                        r2, _, _ = select.select([master_fd], [], [], 0.1)
                        if not r2:
                            break
                        try:
                            chunk = os.read(master_fd, 4096)
                        except OSError:
                            break
                        if not chunk:
                            break
                        buf.extend(chunk)
                    break
    finally:
        os.close(master_fd)
        if rc == -1:
            try:
                _, status = os.waitpid(pid, 0)
                rc = os.waitstatus_to_exitcode(status)
            except ChildProcessError:
                pass

    text = buf.decode("utf-8", errors="replace")
    if password:
        text = text.replace(password, "[REDACTED]")
    return rc, text


def push_vyos_config(
    name: str,
    host: str,
    set_file: Path,
    jump_host: Optional[str] = None,
) -> None:
    cmds = load_vyos_set_commands(set_file)
    print(f"\n=== Pushing VyOS 1.5 config to {name} ({host}"
          f"{f' via {jump_host}' if jump_host else ''}) ===")

    # Build a vbash configuration script executed cleanly over non-interactive SSH
    script_lines = [
        "source /opt/vyatta/etc/functions/script-template",
        "configure",
    ]
    for c in cmds:
        script_lines.append(c)
    script_lines.extend([
        "commit",
        "save",
        "exit",
    ])
    inner_script = "\n".join(script_lines)
    remote_cmd = f"/bin/vbash -s <<'VYOS_CFG_EOF'\n{inner_script}\nVYOS_CFG_EOF"

    rc, out = run_ssh_pty_password(
        host=host,
        user="vyos",
        password=LAB_PASSWORD,
        remote_cmd=remote_cmd,
        jump_host=jump_host,
        timeout=120,
    )
    print(out.strip())
    if rc != 0:
        raise RuntimeError(f"Failed pushing VyOS config to {name} (rc={rc})")
    if "Commit failed" in out or "Configuration path:" in out and "is not valid" in out:
        raise RuntimeError(f"VyOS configuration error detected on {name}:\n{out}")


def run_vyos_op(
    host: str,
    op_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 30,
) -> Tuple[int, str]:
    remote_cmd = f"/opt/vyatta/bin/vyatta-op-cmd-wrapper {op_cmd}"
    return run_ssh_pty_password(
        host=host,
        user="vyos",
        password=LAB_PASSWORD,
        remote_cmd=remote_cmd,
        jump_host=jump_host,
        timeout=timeout,
    )


def ssh_key_run(host: str, user: str, remote_cmd: str, check: bool = True) -> subprocess.CompletedProcess:
    cmd = ["ssh", *SSH_COMMON_OPTS, "-o", "BatchMode=yes", f"{user}@{host}", remote_cmd]
    return subprocess.run(cmd, text=True, capture_output=True, check=check, timeout=60)


def scp_key_put(local_path: Path, host: str, user: str, remote_path: str) -> None:
    cmd = ["scp", *SSH_COMMON_OPTS, "-o", "BatchMode=yes", str(local_path), f"{user}@{host}:{remote_path}"]
    subprocess.run(cmd, text=True, check=True, timeout=60)


def push_frr_core(host: str = "10.12.0.2", user: str = "netops") -> None:
    print(f"\n=== Pushing FRR config to frr-core ({host}) ===")
    daemons_src = SCRIPT_DIR / "frr-core" / "daemons"
    frr_conf_src = SCRIPT_DIR / "frr-core" / "frr.conf"

    scp_key_put(daemons_src, host, user, "/tmp/daemons.new")
    scp_key_put(frr_conf_src, host, user, "/tmp/frr.conf.new")

    remote_script = """
set -euo pipefail
sudo sysctl -w net.ipv4.ip_forward=1 >/dev/null
printf 'net.ipv4.ip_forward=1\n' | sudo tee /etc/sysctl.d/99-frr.conf >/dev/null
sudo install -o frr -g frr -m 640 /tmp/daemons.new /etc/frr/daemons
sudo install -o frr -g frr -m 640 /tmp/frr.conf.new /etc/frr/frr.conf
rm -f /tmp/daemons.new /tmp/frr.conf.new
sudo systemctl enable frr >/dev/null 2>&1 || true
sudo systemctl restart frr
sleep 2
sudo systemctl is-active frr
"""
    res = ssh_key_run(host, user, remote_script)
    print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)


def can_tcp_connect(host: str, port: int = 22, timeout: float = 2.0) -> bool:
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_for_routing(max_wait: int = 90) -> bool:
    print(f"\n=== Waiting for OSPF FULL and eBGP Established (up to {max_wait}s) ===")
    deadline = time.time() + max_wait
    while time.time() < deadline:
        try:
            r_ospf = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip ospf neighbor'", check=False)
            r_bgp = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip bgp summary'", check=False)
            r_route = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip route'", check=False)
            ospf_ok = "Full/" in r_ospf.stdout
            bgp_ok = ("10.23.0.2" in r_bgp.stdout) and ("Idle" not in r_bgp.stdout) and ("Active" not in r_bgp.stdout) and ("Connect" not in r_bgp.stdout)
            route_ok = "198.51.100.0/24" in r_route.stdout and "10.20.0.0/24" in r_route.stdout
            if ospf_ok and bgp_ok and route_ok:
                print("Routing converged on frr-core!")
                print("--- frr-core OSPF neighbors ---")
                print(r_ospf.stdout.strip())
                print("--- frr-core BGP summary ---")
                print(r_bgp.stdout.strip())
                print("--- frr-core IP route ---")
                print(r_route.stdout.strip())
                return True
        except Exception as exc:
            print(f"[wait] transient check error: {exc}")
        time.sleep(4)
    return False


def verify_all() -> None:
    print("\n=== Verifying vyos-r1 ===")
    for cmd in [
        "show ip ospf neighbor",
        "show ip route",
        "show firewall ipv4 forward filter",
    ]:
        rc, out = run_vyos_op("10.20.0.1", cmd)
        print(f"--- vyos-r1: {cmd} (rc={rc}) ---")
        print(out.strip())

    print("\n=== Verifying vyos-r2 ===")
    jump = None if can_tcp_connect("10.23.0.2", 22) else "netops@10.12.0.2"
    for cmd in [
        "show ip bgp summary",
        "show ip route",
    ]:
        rc, out = run_vyos_op("10.23.0.2", cmd, jump_host=jump)
        print(f"--- vyos-r2: {cmd} (rc={rc}) ---")
        print(out.strip())

    print("\n=== Verifying end-to-end ping from sensor to RFC 5737 c2srv IPs ===")
    for ip in ["10.20.0.1", "10.12.0.2", "10.23.0.2", "198.51.100.1", "198.51.100.10", "198.51.100.20", "198.51.100.30"]:
        res = subprocess.run(["ping", "-c", "2", "-W", "2", ip], text=True, capture_output=True)
        status = "OK" if res.returncode == 0 else "FAIL"
        print(f"  ping {ip}: {status}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Push and verify baseline configs for vyos-r1, frr-core, vyos-r2.")
    parser.add_argument("--verify-only", action="store_true", help="Skip pushing configs; only verify state.")
    parser.add_argument("--skip-verify", action="store_true", help="Push configs without waiting for full verification.")
    args = parser.parse_args()

    if not args.verify_only:
        # 1. Configure vyos-r1 first so 10.12.0.0/30 routing works from sensor
        push_vyos_config("vyos-r1", "10.20.0.1", SCRIPT_DIR / "vyos-r1.set")
        time.sleep(2)

        # 2. Configure frr-core (reachable via vyos-r1 -> 10.12.0.2)
        push_frr_core("10.12.0.2", "netops")
        time.sleep(2)

        # 3. Configure vyos-r2 (use ProxyJump via frr-core if direct route not up yet)
        jump = None if can_tcp_connect("10.23.0.2", 22) else "netops@10.12.0.2"
        push_vyos_config("vyos-r2", "10.23.0.2", SCRIPT_DIR / "vyos-r2.set", jump_host=jump)

    if not args.skip_verify:
        converged = wait_for_routing(max_wait=90)
        verify_all()
        if not converged:
            print("WARNING: Routing did not fully converge within timeout.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
