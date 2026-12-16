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
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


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
    # Redact any password values that might echo back
    for secret in (LAB_PASSWORD, "ChangeMe-Lab-BgpKey", "ChangeMe-Lab-ApiKey"):
        if secret:
            out = out.replace(secret, "[REDACTED]")
    print(out.strip())
    if rc != 0:
        raise RuntimeError(f"Failed applying VyOS config to {name} (rc={rc})")
    if "Commit failed" in out or ("Configuration path:" in out and "is not valid" in out):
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


def apply_frr_host_settings(host_dict: Dict[str, Any], host: str = "10.12.0.2", user: str = "netops") -> None:
    """Apply SSH ListenAddress, remote rsyslog, and timesyncd NTP settings on frr-core safely."""
    ssh_cfg = host_dict.get("ssh") if isinstance(host_dict.get("ssh"), dict) else {}
    log_cfg = host_dict.get("logging") if isinstance(host_dict.get("logging"), dict) else {}
    ntp_cfg = host_dict.get("ntp") if isinstance(host_dict.get("ntp"), dict) else {}

    listen_addrs = [str(x).strip() for x in ssh_cfg.get("listen_addresses", []) if str(x).strip()]
    syslog_hosts = [str(x).strip() for x in log_cfg.get("remote_syslog_hosts", []) if str(x).strip()]
    ntp_servers = [str(x).strip() for x in ntp_cfg.get("servers", []) if str(x).strip()]

    # Build sshd listen drop-in content
    if listen_addrs:
        sshd_dropin = "".join(f"ListenAddress {addr}\n" for addr in listen_addrs)
    else:
        sshd_dropin = "ListenAddress 0.0.0.0\n"

    # Build rsyslog remote forwarding drop-in
    rsyslog_dropin = "".join(f"*.* @{h}:514\n" for h in syslog_hosts)

    # Build timesyncd NTP drop-in
    ntp_dropin = f"[Time]\nNTP={' '.join(ntp_servers)}\n" if ntp_servers else ""

    remote_script = f"""
set -euo pipefail

# 1. SSH ListenAddress configuration (switch Ubuntu 24.04 ssh.socket -> ssh.service safely)
sudo mkdir -p /etc/ssh/sshd_config.d
cat <<'EOF' | sudo tee /etc/ssh/sshd_config.d/99-netops-listen.conf >/dev/null
{sshd_dropin}EOF
sudo sshd -t
if systemctl is-active --quiet ssh.socket 2>/dev/null || systemctl is-enabled --quiet ssh.socket 2>/dev/null; then
  sudo systemctl stop ssh.socket || true
  sudo systemctl disable ssh.socket || true
  sudo systemctl enable ssh.service || true
  sudo systemctl restart ssh.service
else
  sudo systemctl reload ssh.service 2>/dev/null || sudo systemctl restart ssh.service
fi

# 2. Remote syslog forwarding
sudo mkdir -p /etc/rsyslog.d
if [ -n {shlex.quote(rsyslog_dropin)} ]; then
  printf %s {shlex.quote(rsyslog_dropin)} | sudo tee /etc/rsyslog.d/99-netops-remote.conf >/dev/null
else
  sudo rm -f /etc/rsyslog.d/99-netops-remote.conf
fi
if systemctl list-unit-files rsyslog.service 2>/dev/null | grep -q rsyslog.service; then
  sudo systemctl restart rsyslog || true
fi

# 3. NTP configuration via systemd-timesyncd
sudo mkdir -p /etc/systemd/timesyncd.conf.d
if [ -n {shlex.quote(ntp_dropin)} ]; then
  printf %s {shlex.quote(ntp_dropin)} | sudo tee /etc/systemd/timesyncd.conf.d/99-netops-ntp.conf >/dev/null
else
  sudo rm -f /etc/systemd/timesyncd.conf.d/99-netops-ntp.conf
fi
if systemctl list-unit-files systemd-timesyncd.service 2>/dev/null | grep -q systemd-timesyncd.service; then
  sudo systemctl restart systemd-timesyncd || true
fi

echo "frr-core host settings applied: ssh={listen_addrs} syslog={syslog_hosts} ntp={ntp_servers}"
"""
    res = ssh_key_run(host, user, remote_script)
    print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)


def push_frr_dir(frr_dir: Path, host: str = "10.12.0.2", user: str = "netops") -> None:
    """Push FRR routing config + host.json security settings to frr-core."""
    print(f"\n=== Applying FRR + host config to frr-core ({host}) from {frr_dir} ===")
    daemons_src = frr_dir / "daemons"
    frr_conf_src = frr_dir / "frr.conf"
    host_json_src = frr_dir / "host.json"

    if not frr_conf_src.is_file():
        raise FileNotFoundError(f"Missing {frr_conf_src}")

    scp_key_put(frr_conf_src, host, user, "/tmp/frr.conf.new")
    install_daemons = ""
    if daemons_src.is_file():
        scp_key_put(daemons_src, host, user, "/tmp/daemons.new")
        install_daemons = (
            "sudo install -o frr -g frr -m 640 /tmp/daemons.new /etc/frr/daemons\n"
            "rm -f /tmp/daemons.new\n"
        )

    remote_script = f"""
set -euo pipefail
sudo sysctl -w net.ipv4.ip_forward=1 >/dev/null
printf 'net.ipv4.ip_forward=1\\n' | sudo tee /etc/sysctl.d/99-frr.conf >/dev/null
{install_daemons}sudo install -o frr -g frr -m 640 /tmp/frr.conf.new /etc/frr/frr.conf
rm -f /tmp/frr.conf.new
sudo systemctl enable frr >/dev/null 2>&1 || true
sudo systemctl restart frr
sleep 2
sudo systemctl is-active frr
"""
    res = ssh_key_run(host, user, remote_script)
    print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)

    if host_json_src.is_file():
        host_dict = json.loads(host_json_src.read_text(encoding="utf-8"))
        apply_frr_host_settings(host_dict, host=host, user=user)


def wait_for_routing(max_wait: int = 90) -> bool:
    """Wait for OSPF FULL and eBGP Established on frr-core, kicking BGP retry if needed."""
    print(f"\n=== Waiting for OSPF FULL and eBGP Established (up to {max_wait}s) ===")
    deadline = time.time() + max_wait
    kicked_bgp = False
    start = time.time()
    while time.time() < deadline:
        try:
            r_ospf = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip ospf neighbor'", check=False)
            r_bgp = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show bgp ipv4 unicast summary json'", check=False)
            r_route = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip route'", check=False)
            ospf_ok = "Full/" in r_ospf.stdout
            bgp_ok = False
            try:
                bgp_data = json.loads(r_bgp.stdout)
                peers = bgp_data.get("peers", {})
                peer = peers.get("10.23.0.2", {})
                bgp_ok = str(peer.get("state", "")).lower() == "established"
            except Exception:
                bgp_ok = False
            route_ok = "198.51.100.0/24" in r_route.stdout and "10.20.0.0/24" in r_route.stdout
            if ospf_ok and bgp_ok and route_ok:
                print("Routing converged on frr-core!")
                print("--- frr-core OSPF neighbors ---")
                print(r_ospf.stdout.strip())
                r_bgp_txt = ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'show ip bgp summary'", check=False)
                print("--- frr-core BGP summary ---")
                print(r_bgp_txt.stdout.strip())
                return True
            if ospf_ok and not bgp_ok and not kicked_bgp and (time.time() - start) >= 8:
                ssh_key_run("10.12.0.2", "netops", "sudo vtysh -c 'clear bgp 10.23.0.2'", check=False)
                kicked_bgp = True
        except Exception as exc:
            print(f"[wait] transient check error: {exc}")
        time.sleep(3)
    return False
