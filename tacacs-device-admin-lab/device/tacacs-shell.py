#!/usr/bin/env python3
"""TACACS+-authorized device administration login shell.

Performs real TACACS+ command authorization and start/stop command accounting
against the configured tac_plus-ng server for every command executed via
SSH non-interactive (`-c`) or interactive stdin sessions.
"""

import os
import platform
import pwd
import shlex
import socket
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

from tacacs_plus.client import TACACSClient
from tacacs_plus.flags import TAC_PLUS_ACCT_FLAG_START, TAC_PLUS_ACCT_FLAG_STOP

ENV_PATH = Path(os.environ.get("TACACS_ENV_FILE", "/etc/tacacs-lab/lab-fixtures.env"))
RUNNING_CONFIG_PATH = Path("/etc/device-lab/running-config.conf")
DEVICE_CONFIG_BIN = "/usr/local/sbin/device-config"


def load_env(path: Path) -> Dict[str, str]:
    env: Dict[str, str] = {}
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"% System error: unable to read {path}: {exc}", file=sys.stderr)
        sys.exit(1)
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        env[key] = val
    return env


def get_remote_addr() -> str:
    ssh_client = os.environ.get("SSH_CLIENT", "").strip()
    if ssh_client:
        return ssh_client.split()[0]
    ssh_conn = os.environ.get("SSH_CONNECTION", "").strip()
    if ssh_conn:
        return ssh_conn.split()[0]
    return "127.0.0.1"


def read_config_value(key: str, default: str = "") -> str:
    try:
        for line in RUNNING_CONFIG_PATH.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{key} "):
                return line.split(" ", 1)[1].strip()
    except OSError:
        pass
    return default


def build_cmd_args(cmd: str, args: List[str]) -> List[bytes]:
    avpairs = [b"service=shell", f"cmd={cmd}".encode("utf-8")]
    for arg in args:
        avpairs.append(f"cmd-arg={arg}".encode("utf-8"))
    return avpairs


def authorize_command(
    client: TACACSClient,
    username: str,
    cmd: str,
    args: List[str],
    rem_addr: str,
) -> Tuple[bool, str]:
    avpairs = build_cmd_args(cmd, args)
    try:
        resp = client.authorize(
            username,
            arguments=avpairs,
            rem_addr=rem_addr,
            port="ssh",
        )
    except Exception as exc:
        return False, f"TACACS+ authorization error: {exc}"
    return bool(resp.valid), (resp.server_msg or "")


def account_command(
    client: TACACSClient,
    username: str,
    flags: int,
    task_id: str,
    cmd: str,
    args: List[str],
    rem_addr: str,
    status: int | None = None,
) -> None:
    avpairs = [
        b"service=shell",
        f"task_id={task_id}".encode("utf-8"),
        f"cmd={cmd}".encode("utf-8"),
    ]
    for arg in args:
        avpairs.append(f"cmd-arg={arg}".encode("utf-8"))
    if status is not None:
        avpairs.append(f"status={status}".encode("utf-8"))
    try:
        client.account(
            username,
            flags,
            arguments=avpairs,
            rem_addr=rem_addr,
            port="ssh",
        )
    except Exception as exc:
        print(f"% Warning: TACACS+ accounting failed: {exc}", file=sys.stderr)


def execute_device_command(
    cmd: str,
    args: List[str],
    full_cmd: str,
    username: str,
    tacacs_server_ip: str,
) -> int:
    if cmd == "show":
        if args == ["version"]:
            configured_host = read_config_value("hostname", socket.gethostname())
            print(f"Device Hostname : {configured_host} (system: {socket.gethostname()})")
            print(f"Operating System: {platform.system()} {platform.release()} ({platform.machine()})")
            print(f"TACACS+ Server  : {tacacs_server_ip}")
            print(f"Current User    : {username}")
            return 0
        if args == ["interfaces"]:
            proc = subprocess.run(["ip", "-br", "addr"], check=False)
            return proc.returncode
        if args == ["running-config"]:
            try:
                sys.stdout.write(RUNNING_CONFIG_PATH.read_text(encoding="utf-8"))
                return 0
            except OSError as exc:
                print(f"% Error reading running-config: {exc}", file=sys.stderr)
                return 1
        if args == ["hostname"]:
            print(read_config_value("hostname", socket.gethostname()))
            return 0
        print(f"% Unknown command: {full_cmd}", file=sys.stderr)
        return 1

    if cmd == "configure":
        if len(args) >= 2 and args[0] in ("hostname", "description", "banner"):
            subcmd = args[0]
            value = " ".join(args[1:])
            proc = subprocess.run(
                ["sudo", "-n", DEVICE_CONFIG_BIN, subcmd, value],
                check=False,
            )
            return proc.returncode
        print(f"% Unknown command: {full_cmd}", file=sys.stderr)
        return 1

    print(f"% Unknown command: {full_cmd}", file=sys.stderr)
    return 1


def run_line(
    line: str,
    client: TACACSClient,
    username: str,
    tacacs_server_ip: str,
    rem_addr: str,
    seq: int,
) -> int:
    full_cmd = line.strip()
    if not full_cmd:
        return 0
    try:
        tokens = shlex.split(full_cmd)
    except ValueError as exc:
        print(f"% Parse error: {exc}", file=sys.stderr)
        return 2
    if not tokens:
        return 0

    cmd, args = tokens[0], tokens[1:]

    allowed, server_msg = authorize_command(client, username, cmd, args, rem_addr)
    if not allowed:
        msg = (
            f"% Authorization failed: TACACS+ server denied command "
            f"'{full_cmd}' for user '{username}'"
        )
        if server_msg:
            msg = f"{msg} ({server_msg})"
        print(msg, file=sys.stderr)
        return 13

    task_id = str(os.getpid() * 1000 + seq)
    account_command(
        client,
        username,
        TAC_PLUS_ACCT_FLAG_START,
        task_id,
        cmd,
        args,
        rem_addr,
    )

    rc = execute_device_command(cmd, args, full_cmd, username, tacacs_server_ip)

    account_command(
        client,
        username,
        TAC_PLUS_ACCT_FLAG_STOP,
        task_id,
        cmd,
        args,
        rem_addr,
        status=rc,
    )
    return rc


def main(argv: List[str]) -> int:
    env = load_env(ENV_PATH)
    server_ip = env.get("TACACS_SERVER_IP")
    secret = env.get("TACACS_SHARED_SECRET")
    port = int(env.get("TACACS_PORT", "49"))
    if not server_ip or not secret:
        print("% System error: TACACS+ server configuration incomplete", file=sys.stderr)
        return 1

    username = pwd.getpwuid(os.getuid()).pw_name
    rem_addr = get_remote_addr()
    client = TACACSClient(server_ip, port, secret, timeout=10)

    # Non-interactive invocation: tacacs-shell -c "<command>"
    if len(argv) >= 2 and argv[1] == "-c":
        command_str = " ".join(argv[2:])
        return run_line(command_str, client, username, server_ip, rem_addr, seq=1)

    # Interactive / stdin line-by-line session
    host = read_config_value("hostname", socket.gethostname())
    is_tty = sys.stdin.isatty()
    last_rc = 0
    seq = 0
    while True:
        try:
            if is_tty:
                sys.stdout.write(f"{username}@{host}> ")
                sys.stdout.flush()
            line = sys.stdin.readline()
            if not line:
                break
        except (EOFError, KeyboardInterrupt):
            if is_tty:
                sys.stdout.write("\n")
            break

        stripped = line.strip()
        if not stripped:
            continue
        if stripped in ("exit", "quit", "logout"):
            break

        seq += 1
        last_rc = run_line(stripped, client, username, server_ip, rem_addr, seq=seq)

    return last_rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
