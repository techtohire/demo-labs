#!/usr/bin/env python3
"""
Shared SSH transport and device-push helpers for VyOS 1.5 and Ubuntu/FRR routers.

Uses Python 3 standard library only so all device scripts run cleanly on `ci`
without external dependency requirements.
"""

from __future__ import annotations

import json
import os
import pty
import select
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple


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

BEGIN_MARKER = "__NETOPS_BEGIN_OUTPUT__"
END_MARKER = "__NETOPS_END_OUTPUT__"


def resolve_devices_root(config_dir: Path) -> Path:
    """Resolve either `<dir>/devices/` or flat `<dir>/` containing router configs."""
    candidate = config_dir / "devices"
    if candidate.is_dir() and any(
        [
            (candidate / "vyos-r1.set").is_file(),
            (candidate / "vyos-r2.set").is_file(),
            (candidate / "frr-core" / "frr.conf").is_file(),
        ]
    ):
        return candidate
    return config_dir


def load_vyos_set_commands(path: Path) -> List[str]:
    cmds: List[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cmds.append(line)
    return cmds


def can_tcp_connect(host: str, port: int = 22, timeout: float = 2.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def vyos_jump_for(host: str) -> Optional[str]:
    """Use direct SSH to vyos-r2 when reachable, else ProxyJump via frr-core."""
    if host == "10.23.0.2" and not can_tcp_connect(host, 22):
        return "netops@10.12.0.2"
    return None


def run_ssh_pty_password(
    host: str,
    user: str,
    password: str,
    remote_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 120,
) -> Tuple[int, str]:
    """Run an SSH command authenticating via publickey first, falling back to PTY password."""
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

    text = buf.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    if password:
        text = text.replace(password, "[REDACTED]")
    return rc, text


def extract_marked_output(raw_text: str) -> str:
    """Extract clean command stdout between BEGIN_MARKER and END_MARKER."""
    b_idx = raw_text.find(BEGIN_MARKER)
    if b_idx != -1:
        after = raw_text[b_idx + len(BEGIN_MARKER):]
        e_idx = after.find(END_MARKER)
        if e_idx != -1:
            return after[:e_idx].strip("\n")
        return after.strip("\n")
    return raw_text


def run_vyos_op(
    host: str,
    op_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 45,
) -> Tuple[int, str]:
    """Run a VyOS operational command over SSH and return clean stdout."""
    remote_cmd = (
        f"printf '\\n{BEGIN_MARKER}\\n'; "
        f"/opt/vyatta/bin/vyatta-op-cmd-wrapper {op_cmd}; "
        f"rc=$?; printf '\\n{END_MARKER}\\n'; exit $rc"
    )
    rc, raw = run_ssh_pty_password(
        host=host,
        user="vyos",
        password=LAB_PASSWORD,
        remote_cmd=remote_cmd,
        jump_host=jump_host,
        timeout=timeout,
    )
    return rc, extract_marked_output(raw)


def run_vyos_shell(
    host: str,
    shell_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 45,
) -> Tuple[int, str]:
    """Run a Linux shell command on a VyOS router over SSH and return clean stdout."""
    remote_cmd = (
        f"printf '\\n{BEGIN_MARKER}\\n'; "
        f"{shell_cmd}; "
        f"rc=$?; printf '\\n{END_MARKER}\\n'; exit $rc"
    )
    rc, raw = run_ssh_pty_password(
        host=host,
        user="vyos",
        password=LAB_PASSWORD,
        remote_cmd=remote_cmd,
        jump_host=jump_host,
        timeout=timeout,
    )
    return rc, extract_marked_output(raw)


def push_vyos_set_file(
    name: str,
    host: str,
    set_file: Path,
    jump_host: Optional[str] = None,
    timeout: int = 120,
) -> str:
    """Apply a VyOS 1.5 set/delete config file via /bin/vbash, commit, and save."""
    cmds = load_vyos_set_commands(set_file)
    print(
        f"\n=== Applying VyOS 1.5 config to {name} ({host}"
        f"{f' via {jump_host}' if jump_host else ''}) from {set_file} ==="
    )

    script_lines = [
        "source /opt/vyatta/etc/functions/script-template",
        "configure",
    ]
    script_lines.extend(cmds)
    script_lines.extend([
        "commit",
        "save",
        "exit",
    ])
    inner_script = "\n".join(script_lines)
    remote_cmd = (
        f"printf '\\n{BEGIN_MARKER}\\n'; "
        f"/bin/vbash -s <<'VYOS_CFG_EOF'\n{inner_script}\nVYOS_CFG_EOF\n"
        f"rc=$?; printf '\\n{END_MARKER}\\n'; exit $rc"
    )

    rc, raw = run_ssh_pty_password(
        host=host,
        user="vyos",
        password=LAB_PASSWORD,
        remote_cmd=remote_cmd,
        jump_host=jump_host,
        timeout=timeout,
    )
    out = extract_marked_output(raw)
    if LAB_PASSWORD:
        out = out.replace(LAB_PASSWORD, "[REDACTED]")
    if out.strip():
        print(out.strip())
    if rc != 0:
        raise RuntimeError(f"Failed applying VyOS config to {name} (rc={rc})")
    if (
        "Commit failed" in out
        or "Set failed" in out
        or ("Configuration path:" in out and "is not valid" in out)
    ):
        raise RuntimeError(f"VyOS configuration error detected on {name}:\n{out}")
    return out


def ssh_key_run(
    host: str,
    user: str,
    remote_cmd: str,
    check: bool = True,
    timeout: int = 60,
) -> subprocess.CompletedProcess:
    cmd = ["ssh", "-n", *SSH_COMMON_OPTS, "-o", "BatchMode=yes", f"{user}@{host}", remote_cmd]
    return subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        check=check,
        timeout=timeout,
    )


def scp_key_put(local_path: Path, host: str, user: str, remote_path: str, timeout: int = 60) -> None:
    cmd = ["scp", *SSH_COMMON_OPTS, "-o", "BatchMode=yes", str(local_path), f"{user}@{host}:{remote_path}"]
    subprocess.run(cmd, stdin=subprocess.DEVNULL, text=True, check=True, timeout=timeout)


def push_frr_dir(frr_dir: Path, host: str = "10.12.0.2", user: str = "netops") -> None:
    """Push FRR routing config and management-only SSH drop-in to frr-core."""
    print(f"\n=== Applying FRR + SSH mgmt config to frr-core ({host}) from {frr_dir} ===")
    daemons_src = frr_dir / "daemons"
    frr_conf_src = frr_dir / "frr.conf"
    sshd_listen_src = frr_dir / "sshd_listen.conf"

    if not frr_conf_src.is_file():
        raise FileNotFoundError(f"Missing {frr_conf_src}")

    scp_key_put(frr_conf_src, host, user, "/tmp/frr.conf.new")

    has_daemons = daemons_src.is_file()
    if has_daemons:
        scp_key_put(daemons_src, host, user, "/tmp/daemons.new")

    has_sshd_listen = sshd_listen_src.is_file()
    if has_sshd_listen:
        scp_key_put(sshd_listen_src, host, user, "/tmp/sshd_listen.conf.new")

    daemons_block = ""
    if has_daemons:
        daemons_block = """
if [ ! -f /etc/frr/daemons ] || ! sudo cmp -s /tmp/daemons.new /etc/frr/daemons; then
  sudo install -o frr -g frr -m 640 /tmp/daemons.new /etc/frr/daemons
  need_frr_restart=1
fi
rm -f /tmp/daemons.new
"""

    sshd_block = ""
    if has_sshd_listen:
        sshd_block = """
# Management-plane SSH listen restriction (handles Ubuntu 24.04 ssh.socket cleanly)
sudo mkdir -p /etc/ssh/sshd_config.d /run/sshd
sudo chmod 0755 /run/sshd
sudo rm -f /etc/ssh/sshd_config.d/99-netops-listen.conf
need_ssh_reload=0
if [ ! -f /etc/ssh/sshd_config.d/99-mgmt-only.conf ] || ! sudo cmp -s /tmp/sshd_listen.conf.new /etc/ssh/sshd_config.d/99-mgmt-only.conf; then
  sudo install -o root -g root -m 644 /tmp/sshd_listen.conf.new /etc/ssh/sshd_config.d/99-mgmt-only.conf
  need_ssh_reload=1
fi
rm -f /tmp/sshd_listen.conf.new

# Validate sshd config before touching the daemon
sudo sshd -t

if systemctl is-active --quiet ssh.socket 2>/dev/null || systemctl is-enabled --quiet ssh.socket 2>/dev/null; then
  sudo systemctl disable --now ssh.socket 2>/dev/null || true
  sudo systemctl stop ssh.service 2>/dev/null || true
  sudo pkill -f 'sshd: /usr/sbin/sshd -D' 2>/dev/null || true
  sleep 1
  sudo systemctl enable --now ssh.service
elif [ "$need_ssh_reload" -eq 1 ] || ! systemctl is-active --quiet ssh.service 2>/dev/null; then
  sudo systemctl stop ssh.service 2>/dev/null || true
  sudo pkill -f 'sshd: /usr/sbin/sshd -D' 2>/dev/null || true
  sleep 1
  sudo systemctl enable --now ssh.service
fi
echo "frr-core SSH sockets:"
ss -tlnH sport = :22 || true
"""

    remote_script = f"""
set -euo pipefail
sudo sysctl -w net.ipv4.ip_forward=1 >/dev/null
printf 'net.ipv4.ip_forward=1\\n' | sudo tee /etc/sysctl.d/99-frr.conf >/dev/null

need_frr_restart=0
{daemons_block}
if [ ! -f /etc/frr/frr.conf ] || ! sudo cmp -s /tmp/frr.conf.new /etc/frr/frr.conf; then
  sudo install -o frr -g frr -m 640 /tmp/frr.conf.new /etc/frr/frr.conf
  need_frr_restart=1
fi
rm -f /tmp/frr.conf.new

sudo systemctl enable frr >/dev/null 2>&1 || true
if [ "$need_frr_restart" -eq 1 ] || ! sudo systemctl is-active --quiet frr; then
  sudo systemctl restart frr
  sleep 2
  echo "frr restarted: $(sudo systemctl is-active frr)"
else
  echo "frr unchanged and active: $(sudo systemctl is-active frr)"
fi
{sshd_block}
"""
    res = ssh_key_run(host, user, remote_script, check=False)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    if res.returncode != 0:
        raise RuntimeError(
            f"Failed applying FRR/SSH config to {host} (rc={res.returncode})"
        )


def wait_for_routing(max_wait: int = 90) -> bool:
    """Wait for OSPF FULL, eBGP Established (>=2 prefixes), and end-to-end routes."""
    print(f"\n=== Waiting for OSPF FULL and eBGP Established (up to {max_wait}s) ===")
    deadline = time.time() + max_wait
    kicked_bgp = 0
    start = time.time()
    while time.time() < deadline:
        try:
            r_ospf = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip ospf neighbor'", check=False)
            r_bgp = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show bgp ipv4 unicast summary json'", check=False)
            r_route = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip route'", check=False)
            ospf_ok = "Full/" in r_ospf.stdout
            bgp_ok = False
            pfx_rcd = 0
            try:
                bgp_data = json.loads(r_bgp.stdout)
                peers = bgp_data.get("peers", {})
                peer = peers.get("10.23.0.2", {})
                state = str(peer.get("state", "")).lower()
                pfx_rcd = int(peer.get("pfxRcd", 0))
                bgp_ok = (state == "established") and (pfx_rcd >= 2)
            except Exception:
                bgp_ok = False
            route_ok = (
                "198.51.100.0/24" in r_route.stdout
                and "10.20.0.0/24" in r_route.stdout
                and "10.255.0.3/32" in r_route.stdout
            )
            r1_route_ok = False
            if ospf_ok and bgp_ok and route_ok:
                rc_r1, out_r1 = run_vyos_op("10.20.0.1", "show ip route 198.51.100.0/24", timeout=20)
                r1_route_ok = (rc_r1 == 0) and ("198.51.100.0/24" in out_r1) and ("not in table" not in out_r1.lower())
            if ospf_ok and bgp_ok and route_ok and r1_route_ok:
                print(f"Routing converged on frr-core and vyos-r1 (eBGP pfxRcd={pfx_rcd})!")
                print("--- frr-core OSPF neighbors ---")
                print(r_ospf.stdout.strip())
                r_bgp_txt = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show bgp ipv4 unicast summary'", check=False)
                print("--- frr-core BGP summary ---")
                print(r_bgp_txt.stdout.strip())
                return True
            elapsed = time.time() - start
            if ospf_ok and not bgp_ok and ((kicked_bgp == 0 and elapsed >= 6) or (kicked_bgp == 1 and elapsed >= 22)):
                ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'clear bgp 10.23.0.2'", check=False)
                kicked_bgp += 1
        except Exception as exc:
            print(f"[wait] transient check error: {exc}")
        time.sleep(3)
    return False
