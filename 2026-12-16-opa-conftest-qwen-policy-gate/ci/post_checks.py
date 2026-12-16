#!/usr/bin/env python3
"""
Post-deploy live routing and reachability verification for the OPA/Conftest lab.

Run on the `ci` node (10.20.0.50) after `devices/deploy.py` applies approved
configurations to the real routers:
  1. vyos-r1  (10.20.0.1)  : OSPF neighbor 10.255.0.2 (10.12.0.2) is Full
  2. frr-core (10.12.0.2)  : OSPF neighbor 10.255.0.1 (10.12.0.1) is Full
                             AND eBGP peer 10.23.0.2 state is Established
  3. vyos-r2  (10.23.0.2)  : eBGP peer 10.23.0.1 is Established
  4. client1  (10.20.0.10) : real ping -c 3 to:
                               - 10.20.0.1    (vyos-r1 LAN/mgmt)
                               - 10.255.0.2   (frr-core loopback)
                               - 10.255.0.3   (vyos-r2 loopback)
                               - 198.51.100.1 (vyos-r2 far-side LAN)

Retries OSPF/BGP checks up to --timeout seconds (default 45s) to allow BGP MD5
session cutover to re-establish. Exits 0 only if ALL checks pass.
"""

import argparse
import json
import os
import pty
import re
import select
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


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

PING_TARGETS = [
    ("10.20.0.1", "vyos-r1 LAN"),
    ("10.255.0.2", "frr-core lo"),
    ("10.255.0.3", "vyos-r2 lo"),
    ("198.51.100.1", "vyos-r2 far LAN"),
]


@dataclass
class CheckResult:
    check: str
    node: str
    target: str
    passed: bool
    detail: str


def can_tcp_connect(host: str, port: int = 22, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def run_ssh_key(
    host: str,
    user: str,
    remote_cmd: str,
    timeout: int = 25,
) -> Tuple[int, str, str]:
    cmd = [
        "ssh",
        *SSH_COMMON_OPTS,
        "-o", "BatchMode=yes",
        f"{user}@{host}",
        remote_cmd,
    ]
    try:
        res = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        return res.returncode, res.stdout, res.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"SSH command timed out after {timeout}s"
    except OSError as exc:
        return 127, "", str(exc)


def run_ssh_pty_password(
    host: str,
    user: str,
    password: str,
    remote_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 25,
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
            "ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "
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
                return 124, f"SSH command timed out after {timeout}s"

            rlist, _, _ = select.select([master_fd], [], [], min(0.4, remaining))
            if rlist:
                try:
                    chunk = os.read(master_fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                buf.extend(chunk)
                lower_tail = buf[-512:].decode("utf-8", errors="ignore").lower()
                if not sent_pw and "password:" in lower_tail:
                    time.sleep(0.1)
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


def run_vyos_op(
    host: str,
    op_cmd: str,
    jump_host: Optional[str] = None,
    timeout: int = 25,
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


def parse_ospf_neighbor_full(text: str, router_id: str, peer_ip: str) -> Tuple[bool, str]:
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if router_id in line or peer_ip in line:
            match = re.search(r"\b(Full(?:/\S+)?)\b", line)
            if match:
                return True, f"state={match.group(1)}"
            return False, f"non-Full line: {line[:80]}"
    return False, f"neighbor {router_id} ({peer_ip}) not found"


def check_vyos_r1_ospf() -> CheckResult:
    rc, out = run_vyos_op("10.20.0.1", "show ip ospf neighbor")
    if rc != 0:
        return CheckResult("OSPF", "vyos-r1", "10.255.0.2 (10.12.0.2)", False, f"SSH rc={rc}")
    ok, detail = parse_ospf_neighbor_full(out, "10.255.0.2", "10.12.0.2")
    return CheckResult("OSPF", "vyos-r1", "10.255.0.2 (10.12.0.2)", ok, detail)


def check_frr_core_ospf() -> CheckResult:
    rc, out, err = run_ssh_key("10.12.0.2", "netops", 'sudo vtysh -c "show ip ospf neighbor"')
    if rc != 0:
        msg = err.strip() or f"SSH rc={rc}"
        return CheckResult("OSPF", "frr-core", "10.255.0.1 (10.12.0.1)", False, msg[:80])
    ok, detail = parse_ospf_neighbor_full(out, "10.255.0.1", "10.12.0.1")
    return CheckResult("OSPF", "frr-core", "10.255.0.1 (10.12.0.1)", ok, detail)


def check_frr_core_bgp() -> CheckResult:
    rc, out, err = run_ssh_key(
        "10.12.0.2",
        "netops",
        'sudo vtysh -c "show bgp ipv4 unicast summary json"',
    )
    if rc != 0:
        msg = err.strip() or f"SSH rc={rc}"
        return CheckResult("BGP", "frr-core", "10.23.0.2 (AS 65002)", False, msg[:80])

    try:
        data = json.loads(out)
    except json.JSONDecodeError as exc:
        return CheckResult("BGP", "frr-core", "10.23.0.2 (AS 65002)", False, f"invalid JSON: {exc}")

    peers = None
    if isinstance(data, dict):
        if "ipv4Unicast" in data and isinstance(data["ipv4Unicast"], dict):
            peers = data["ipv4Unicast"].get("peers")
        elif "peers" in data:
            peers = data.get("peers")

    if not isinstance(peers, dict) or "10.23.0.2" not in peers:
        return CheckResult("BGP", "frr-core", "10.23.0.2 (AS 65002)", False, "peer 10.23.0.2 missing")

    peer = peers["10.23.0.2"]
    state = str(peer.get("state", "unknown"))
    pfx = peer.get("pfxRcd", peer.get("prefixReceivedCount", "?"))
    ok = state == "Established"
    return CheckResult("BGP", "frr-core", "10.23.0.2 (AS 65002)", ok, f"state={state}, pfxRcd={pfx}")


def parse_vyos_bgp_summary(text: str, peer_ip: str) -> Tuple[bool, str]:
    """
    In VyOS/FRR `show bgp summary`, an Established peer shows a numeric prefix
    count (e.g. `2`, `3`, `0`) in the State/PfxRcd column; non-established
    states show words like `Idle`, `Connect`, `Active`, `OpenSent`, `OpenConfirm`.
    """
    non_est_words = ("idle", "connect", "active", "opensent", "openconfirm", "admin")
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        if parts and parts[0] == peer_ip:
            # Standard FRR/VyOS summary row has >= 10 columns:
            # Neighbor V AS MsgRcvd MsgSent TblVer InQ OutQ Up/Down State/PfxRcd [PfxSnt Desc]
            state_col = parts[9] if len(parts) >= 10 else parts[-1]
            lower_line = line.lower()
            if state_col.isdigit():
                return True, f"state=Established, pfxRcd={state_col}"
            if state_col.lower() == "established":
                return True, "state=Established"
            if any(w in state_col.lower() for w in non_est_words):
                return False, f"state={state_col}"
            if "established" in lower_line:
                return True, "state=Established"
            return False, f"state={state_col}"
    return False, f"peer {peer_ip} not found in show bgp summary"


def check_vyos_r2_bgp() -> CheckResult:
    jump = None if can_tcp_connect("10.23.0.2", 22, timeout=2.0) else "netops@10.12.0.2"
    rc, out = run_vyos_op("10.23.0.2", "show bgp summary", jump_host=jump)
    if rc != 0:
        return CheckResult("BGP", "vyos-r2", "10.23.0.1 (AS 65001)", False, f"SSH rc={rc}")
    ok, detail = parse_vyos_bgp_summary(out, "10.23.0.1")
    if jump and ok:
        detail += " (via jump)"
    return CheckResult("BGP", "vyos-r2", "10.23.0.1 (AS 65001)", ok, detail)


def check_client1_pings() -> List[CheckResult]:
    results: List[CheckResult] = []
    for ip, label in PING_TARGETS:
        rc, out, err = run_ssh_key(
            "10.20.0.10",
            "netops",
            f"ping -c 3 -W 2 {ip}",
            timeout=15,
        )
        if rc == 0:
            loss_m = re.search(r"(\d+% packet loss)", out)
            rtt_m = re.search(r"rtt [^=]+=\s*([0-9./]+ ms)", out)
            bits = []
            if loss_m:
                bits.append(loss_m.group(1))
            if rtt_m:
                bits.append(f"rtt={rtt_m.group(1)}")
            detail = ", ".join(bits) if bits else "3/3 replies"
            results.append(CheckResult("PING", "client1", f"{ip} ({label})", True, detail))
        else:
            loss_m = re.search(r"(\d+% packet loss)", out)
            detail = loss_m.group(1) if loss_m else (err.strip() or f"ping rc={rc}")
            results.append(CheckResult("PING", "client1", f"{ip} ({label})", False, detail[:80]))
    return results


def print_table(results: List[CheckResult]) -> None:
    headers = ("CHECK", "NODE", "TARGET", "STATUS", "DETAIL")
    rows = [
        (r.check, r.node, r.target, "PASS" if r.passed else "FAIL", r.detail)
        for r in results
    ]
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    fmt = "| " + " | ".join(f"{{:<{w}}}" for w in widths) + " |"

    print(sep)
    print(fmt.format(*headers))
    print(sep)
    for row in rows:
        print(fmt.format(*row))
    print(sep)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify live OSPF, eBGP, and client1 reachability across the lab."
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=45,
        help="Max seconds to wait for OSPF/BGP convergence after deploy (default: 45).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=3.0,
        help="Seconds between retry attempts (default: 3.0).",
    )
    args = parser.parse_args()

    deadline = time.time() + args.timeout
    attempt = 0
    routing_results: List[CheckResult] = []

    print(f"=== Post-Deploy Routing & Reachability Verification (timeout={args.timeout}s) ===")
    while True:
        attempt += 1
        routing_results = [
            check_vyos_r1_ospf(),
            check_frr_core_ospf(),
            check_frr_core_bgp(),
            check_vyos_r2_bgp(),
        ]
        if all(r.passed for r in routing_results):
            print(f"[post_checks] Routing checks converged on attempt {attempt}.")
            break
        remaining = deadline - time.time()
        if remaining <= 0:
            print(f"[post_checks] Routing checks did not fully converge within {args.timeout}s.")
            break
        failed_summary = ", ".join(
            f"{r.node}/{r.check}({r.detail})" for r in routing_results if not r.passed
        )
        print(f"[post_checks] Attempt {attempt} waiting for convergence: {failed_summary}")
        time.sleep(min(args.interval, max(0.5, remaining)))

    # Run client1 ping reachability checks (allow 1 retry if FIB is still settling).
    ping_results = check_client1_pings()
    if not all(r.passed for r in ping_results) and time.time() < deadline:
        time.sleep(2.0)
        ping_results = check_client1_pings()

    all_results = routing_results + ping_results
    print("")
    print_table(all_results)

    passed_count = sum(1 for r in all_results if r.passed)
    total_count = len(all_results)
    if passed_count == total_count:
        print(f"\n[POST-CHECKS PASSED] {passed_count}/{total_count} checks succeeded.")
        return 0

    print(f"\n[POST-CHECKS FAILED] {passed_count}/{total_count} checks succeeded.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
