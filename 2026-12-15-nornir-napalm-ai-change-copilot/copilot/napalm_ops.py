"""Real Nornir + nornir_napalm + napalm-vyos operations (dry run, commit, post-checks, rollback)."""

from __future__ import annotations

import re
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

# Suppress noisy upstream netmiko/tplink DSA deprecation warning on Python 3.12 + cryptography.
warnings.filterwarnings("ignore", message=".*DSA is deprecated.*")

from nornir import InitNornir  # noqa: E402
from nornir.core import Nornir  # noqa: E402
from nornir.core.task import Result, Task  # noqa: E402
from nornir_napalm.plugins.tasks import napalm_get, napalm_ping  # noqa: E402


_BGP_NEIGHBOR_SET_RE = re.compile(
    r"^\s*set\s+protocols\s+bgp(?:\s+\d+)?\s+neighbor\s+(\d{1,3}(?:\.\d{1,3}){3})\b"
)

_VYOS_ERROR_PATTERNS = (
    "Invalid command",
    "Set failed",
    "Delete failed",
    "Configuration path:",
    "not valid",
    "Cannot delete",
    "Commit failed",
    "Failed to",
)

_COMPAT_APPLIED = False


def apply_napalm_vyos_rolling_compat() -> None:
    """Apply runtime getter-parser compatibility for napalm-vyos==0.2.1 on VyOS 1.5 rolling.

    Upstream napalm-vyos==0.2.1 (2019) works natively on VyOS 1.5 rolling for
    load_merge_candidate(), compare_config(), discard_config(), commit_config(),
    rollback(), get_facts(), and ping(). Its three getter parsers
    (get_interfaces, get_interfaces_ip, get_bgp_neighbors) assume VyOS 1.1/1.2
    tabular CLI formats (before MAC/VRF/MTU columns in `show interfaces` and
    before FRR's `IPv4 Unicast Summary:` + PfxSnt/Desc columns in `show bgp summary`).
    Patching those three parser methods at runtime keeps site-packages unmodified
    while letting standard `nornir_napalm` `napalm_get` tasks read real VyOS 1.5 state.
    """
    global _COMPAT_APPLIED
    if _COMPAT_APPLIED:
        return

    from napalm_vyos.vyos import VyOSDriver

    _iface_row_re = re.compile(
        r"^(\S+)\s+(\S+)\s+([0-9a-fA-F:]+|-)\s+\S+\s+(\d+|-)\s+([uAD])/([uAD])(?:\s+(.*))?$"
    )
    _ip_cont_re = re.compile(r"^\s+([0-9a-fA-F:.]+/\d+)\s*$")

    def _vyos15_get_interfaces(self: Any) -> Dict[str, Dict[str, Any]]:
        output = self.device.send_command("show interfaces")
        ifaces: Dict[str, Dict[str, Any]] = {}
        for line in output.splitlines():
            m = _iface_row_re.match(line)
            if not m:
                continue
            name, _ip, mac, mtu_str, state, link, desc = m.groups()
            mtu = int(mtu_str) if mtu_str.isdigit() else -1
            ifaces[name] = {
                "is_up": link == "u",
                "is_enabled": state == "u",
                "description": (desc or "").strip(),
                "last_flapped": -1.0,
                "mtu": mtu,
                "speed": 0,
                "mac_address": "" if mac == "-" else mac,
            }
        return ifaces

    def _vyos15_get_interfaces_ip(self: Any) -> Dict[str, Dict[str, Dict[str, Dict[str, int]]]]:
        output = self.device.send_command("show interfaces")
        result: Dict[str, Dict[str, Dict[str, Dict[str, int]]]] = {}
        current_iface: Optional[str] = None

        def _add_cidr(iface_name: str, cidr: str) -> None:
            if "/" not in cidr:
                return
            addr, plen_str = cidr.split("/", 1)
            if not plen_str.isdigit():
                return
            fam = "ipv6" if ":" in addr else "ipv4"
            result.setdefault(iface_name, {}).setdefault(fam, {})[addr] = {
                "prefix_length": int(plen_str)
            }

        for line in output.splitlines():
            m = _iface_row_re.match(line)
            if m:
                current_iface = m.group(1)
                ip_col = m.group(2)
                if ip_col != "-":
                    _add_cidr(current_iface, ip_col)
                continue
            if current_iface:
                mc = _ip_cont_re.match(line)
                if mc:
                    _add_cidr(current_iface, mc.group(1))
        return result

    def _vyos15_get_bgp_neighbors(self: Any) -> Dict[str, Any]:
        output = self.device.send_command("show bgp summary")
        rid_match = re.search(
            r"BGP router identifier (\d+\.\d+\.\d+\.\d+),\s+local AS number (\d+)",
            output,
        )
        if not rid_match:
            return {}

        router_id = rid_match.group(1)
        local_as = int(rid_match.group(2))
        peers: Dict[str, Dict[str, Any]] = {}

        in_table = False
        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("Neighbor") and "State/PfxRcd" in line:
                in_table = True
                continue
            if not in_table:
                continue
            if line.startswith("Total number of neighbors"):
                break

            parts = line.split()
            if len(parts) < 10 or not re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", parts[0]):
                continue

            peer_ip = parts[0]
            bgp_ver = parts[1]
            remote_as = int(parts[2])
            up_down = parts[8]
            state_tok = parts[9]
            is_admin_down = "(Admin)" in line

            is_up = False
            received_prefixes = -1
            if state_tok.isdigit():
                is_up = True
                received_prefixes = int(state_tok)

            # Parse optional PfxSnt and Description columns when present.
            sent_prefixes = -1
            desc = ""
            if len(parts) >= 11:
                if parts[10] == "(Admin)":
                    # e.g. "Idle (Admin) 0 desc"
                    if len(parts) >= 12 and parts[11].isdigit():
                        sent_prefixes = int(parts[11])
                    if len(parts) >= 13:
                        desc = " ".join(parts[12:])
                else:
                    if parts[10].isdigit():
                        sent_prefixes = int(parts[10])
                    if len(parts) >= 12:
                        desc = " ".join(parts[11:])

            detail = self.device.send_command(f"show bgp neighbors {peer_ip}")
            m_rid = re.search(r"remote router ID (\d+\.\d+\.\d+\.\d+)", detail)
            remote_rid = m_rid.group(1) if m_rid else "0.0.0.0"

            m_acc = re.search(r"(\d+) accepted(?:,|\s+prefixes)", detail)
            accepted_prefixes = int(m_acc.group(1)) if m_acc else (received_prefixes if is_up else -1)

            if not desc:
                m_desc = re.search(r"^\s*Description:\s*(.+?)\s*$", detail, flags=re.MULTILINE)
                if m_desc:
                    desc = m_desc.group(1).strip()

            try:
                uptime = int(self._bgp_time_conversion(up_down))
            except Exception:  # noqa: BLE001
                uptime = -1

            af_name = "ipv6" if bgp_ver == "6" else "ipv4"
            peers[peer_ip] = {
                "description": desc,
                "is_enabled": not is_admin_down,
                "local_as": local_as,
                "is_up": is_up,
                "remote_id": remote_rid,
                "uptime": uptime,
                "remote_as": remote_as,
                "address_family": {
                    af_name: {
                        "sent_prefixes": sent_prefixes,
                        "accepted_prefixes": accepted_prefixes,
                        "received_prefixes": received_prefixes,
                    }
                },
            }

        return {
            "global": {
                "router_id": router_id,
                "peers": peers,
            }
        }

    _orig_rollback = VyOSDriver.rollback

    def _vyos15_rollback(self: Any) -> None:
        _orig_rollback(self)
        # Upstream napalm-vyos==0.2.1 runs `send_config_set(['commit', 'save'])`
        # without exiting configure mode, leaving subsequent operational getters
        # stuck at `[edit]`. Exit cleanly back to operational mode.
        try:
            if self.device.check_config_mode():
                self.device.exit_config_mode()
        except Exception:  # noqa: BLE001
            self.device.exit_config_mode()

    def _vyos15_ping(
        self: Any,
        destination: str,
        source: str = "",
        ttl: int = 255,
        timeout: int = 2,
        size: int = 100,
        count: int = 5,
        vrf: str = "",
    ) -> Dict[str, Any]:
        # Upstream napalm-vyos==0.2.1 assumes an `rtt min/avg/max` final line and
        # crashes with ValueError('---') when ping has 100% packet loss (no RTT line).
        deadline = max(1, int(timeout) * int(count))
        cmd = f"ping {destination} ttl {ttl} deadline {deadline} size {size} count {count}"
        if source:
            cmd += f" interface {source}"
        out = self.device.send_command(cmd)
        if "Unknown host" in out or "Name or service not known" in out:
            return {"error": "Unknown host"}
        if "Network is unreachable" in out or "Host is unreachable" in out:
            return {
                "success": {
                    "probes_sent": int(count),
                    "packet_loss": int(count),
                    "rtt_min": None,
                    "rtt_max": None,
                    "rtt_avg": None,
                    "rtt_stddev": None,
                    "results": [],
                }
            }
        m_pkt = re.search(r"(\d+)\s+packets\s+transmitted,\s+(\d+)\s+received", out)
        if not m_pkt:
            return {"error": f"Unexpected ping output: {out.strip()[:200]}"}
        sent = int(m_pkt.group(1))
        received = int(m_pkt.group(2))
        lost = max(0, sent - received)
        m_rtt = re.search(r"([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)", out)
        if m_rtt:
            rtt_min = float(m_rtt.group(1))
            rtt_avg = float(m_rtt.group(2))
            rtt_max = float(m_rtt.group(3))
            rtt_stddev = float(m_rtt.group(4))
        else:
            rtt_min = rtt_avg = rtt_max = rtt_stddev = None
        return {
            "success": {
                "probes_sent": sent,
                "packet_loss": lost,
                "rtt_min": rtt_min,
                "rtt_max": rtt_max,
                "rtt_avg": rtt_avg,
                "rtt_stddev": rtt_stddev,
                "results": [{"ip_address": destination, "rtt": rtt_avg}] if received > 0 else [],
            }
        }

    VyOSDriver.get_interfaces = _vyos15_get_interfaces
    VyOSDriver.get_interfaces_ip = _vyos15_get_interfaces_ip
    VyOSDriver.get_bgp_neighbors = _vyos15_get_bgp_neighbors
    VyOSDriver.rollback = _vyos15_rollback
    VyOSDriver.ping = _vyos15_ping
    _COMPAT_APPLIED = True


def init_nornir(inventory_config: str | Path) -> Nornir:
    """Initialize Nornir from config.yaml using paths resolved relative to config.yaml."""
    apply_napalm_vyos_rolling_compat()
    cfg_path = Path(inventory_config).resolve()
    inv_dir = cfg_path.parent
    return InitNornir(
        config_file=str(cfg_path),
        inventory={
            "plugin": "SimpleInventory",
            "options": {
                "host_file": str(inv_dir / "hosts.yaml"),
                "group_file": str(inv_dir / "groups.yaml"),
                "defaults_file": str(inv_dir / "defaults.yaml"),
            },
        },
    )


def get_inventory_context_data(nr: Nornir) -> Dict[str, Dict[str, Any]]:
    """Extract clean host metadata dictionary for prompts and post-check logic."""
    out: Dict[str, Dict[str, Any]] = {}
    for name, host in nr.inventory.hosts.items():
        data = dict(host.data)
        data["hostname"] = host.hostname
        out[name] = data
    return out


def extract_added_bgp_neighbors(commands: List[str]) -> List[str]:
    """Identify IPv4 BGP neighbors referenced by `set protocols bgp ... neighbor <ip>` commands."""
    neighbors: List[str] = []
    for cmd in commands:
        match = _BGP_NEIGHBOR_SET_RE.match(cmd)
        if match:
            ip = match.group(1)
            if ip not in neighbors:
                neighbors.append(ip)
    return neighbors


def _normalize_config_lines(commands: List[str]) -> str:
    cleaned = [line.strip() for line in commands if line and line.strip()]
    return "\n".join(cleaned) + ("\n" if cleaned else "")


def _clean_compare_diff(raw_diff: str) -> str:
    """Remove trailing VyOS `[edit]` prompt line from compare_config() output."""
    lines = raw_diff.splitlines()
    while lines and lines[-1].strip() in ("", "[edit]"):
        lines.pop()
    return "\n".join(lines) + ("\n" if lines else "")


def _detect_vyos_error_in_text(text: str) -> Optional[str]:
    for line in text.splitlines():
        for pattern in _VYOS_ERROR_PATTERNS:
            if pattern.lower() in line.lower():
                return line.strip()
    return None


def _task_dry_run(task: Task, commands_by_host: Dict[str, List[str]]) -> Result:
    commands = commands_by_host.get(task.host.name, [])
    config_text = _normalize_config_lines(commands)
    device = task.host.get_connection("napalm", task.nornir.config)

    diff_text = ""
    error_text = ""
    ok = False
    try:
        device.load_merge_candidate(config=config_text)
        diff_text = _clean_compare_diff(device.compare_config() or "")
        inline_err = _detect_vyos_error_in_text(diff_text)
        if inline_err:
            error_text = inline_err
            ok = False
        elif not diff_text.strip() and commands:
            error_text = (
                "NAPALM compare_config() returned an empty diff despite candidate commands. "
                "This typically means the VyOS router rejected the syntax or the commands were already applied."
            )
            ok = False
        else:
            ok = True
    except Exception as exc:  # noqa: BLE001
        error_text = f"{type(exc).__name__}: {exc}"
        ok = False
    finally:
        try:
            device.discard_config()
        except Exception:  # noqa: BLE001
            pass

    return Result(
        host=task.host,
        result={
            "host": task.host.name,
            "ok": ok,
            "diff": diff_text,
            "error": error_text,
            "commands": commands,
        },
        changed=False,
    )


def _task_commit(task: Task, commands_by_host: Dict[str, List[str]]) -> Result:
    commands = commands_by_host.get(task.host.name, [])
    config_text = _normalize_config_lines(commands)
    device = task.host.get_connection("napalm", task.nornir.config)

    diff_text = ""
    error_text = ""
    ok = False
    try:
        device.load_merge_candidate(config=config_text)
        diff_text = _clean_compare_diff(device.compare_config() or "")
        device.commit_config()
        ok = True
    except Exception as exc:  # noqa: BLE001
        error_text = f"{type(exc).__name__}: {exc}"
        ok = False
        try:
            device.discard_config()
        except Exception:  # noqa: BLE001
            pass

    return Result(
        host=task.host,
        result={
            "host": task.host.name,
            "ok": ok,
            "diff": diff_text,
            "error": error_text,
            "commands": commands,
        },
        changed=ok,
    )


def _task_discard(task: Task) -> Result:
    device = task.host.get_connection("napalm", task.nornir.config)
    error_text = ""
    ok = True
    try:
        device.discard_config()
    except Exception as exc:  # noqa: BLE001
        ok = False
        error_text = f"{type(exc).__name__}: {exc}"
    return Result(
        host=task.host,
        result={"host": task.host.name, "ok": ok, "error": error_text},
        changed=False,
    )


def _task_rollback(task: Task) -> Result:
    device = task.host.get_connection("napalm", task.nornir.config)
    error_text = ""
    ok = True
    try:
        device.rollback()
    except Exception as exc:  # noqa: BLE001
        ok = False
        error_text = f"{type(exc).__name__}: {exc}"
    return Result(
        host=task.host,
        result={"host": task.host.name, "ok": ok, "error": error_text},
        changed=ok,
    )


def _filter_targets(nr: Nornir, targets: List[str]) -> Nornir:
    nr.data.reset_failed_hosts()
    target_set = set(targets)
    return nr.filter(filter_func=lambda h: h.name in target_set)


def dry_run_config(nr: Nornir, commands_by_host: Dict[str, List[str]]) -> Dict[str, Dict[str, Any]]:
    """Run real NAPALM load_merge_candidate + compare_config + discard_config via Nornir."""
    sub_nr = _filter_targets(nr, list(commands_by_host.keys()))
    agg = sub_nr.run(
        name="napalm_dry_run",
        task=_task_dry_run,
        commands_by_host=commands_by_host,
    )
    results: Dict[str, Dict[str, Any]] = {}
    for host_name, multi in agg.items():
        if multi.failed and not isinstance(multi[0].result, dict):
            results[host_name] = {
                "host": host_name,
                "ok": False,
                "diff": "",
                "error": str(multi[0].exception or "Nornir dry-run task failed"),
                "commands": commands_by_host.get(host_name, []),
            }
        else:
            results[host_name] = multi[0].result
    return results


def commit_config(nr: Nornir, commands_by_host: Dict[str, List[str]]) -> Dict[str, Dict[str, Any]]:
    """Run real NAPALM load_merge_candidate + commit_config via Nornir."""
    sub_nr = _filter_targets(nr, list(commands_by_host.keys()))
    agg = sub_nr.run(
        name="napalm_commit",
        task=_task_commit,
        commands_by_host=commands_by_host,
    )
    results: Dict[str, Dict[str, Any]] = {}
    for host_name, multi in agg.items():
        if multi.failed and not isinstance(multi[0].result, dict):
            results[host_name] = {
                "host": host_name,
                "ok": False,
                "diff": "",
                "error": str(multi[0].exception or "Nornir commit task failed"),
                "commands": commands_by_host.get(host_name, []),
            }
        else:
            results[host_name] = multi[0].result
    return results


def discard_candidates(nr: Nornir, targets: List[str]) -> Dict[str, Dict[str, Any]]:
    """Ensure candidate config is discarded on all target devices."""
    sub_nr = _filter_targets(nr, targets)
    agg = sub_nr.run(name="napalm_discard", task=_task_discard)
    return {
        host_name: (
            multi[0].result
            if isinstance(multi[0].result, dict)
            else {"host": host_name, "ok": False, "error": str(multi[0].exception)}
        )
        for host_name, multi in agg.items()
    }


def rollback_devices(nr: Nornir, targets: List[str]) -> Dict[str, Dict[str, Any]]:
    """Run real NAPALM rollback() via Nornir on target devices."""
    sub_nr = _filter_targets(nr, targets)
    agg = sub_nr.run(name="napalm_rollback", task=_task_rollback)
    return {
        host_name: (
            multi[0].result
            if isinstance(multi[0].result, dict)
            else {"host": host_name, "ok": False, "error": str(multi[0].exception)}
        )
        for host_name, multi in agg.items()
    }


def _extract_bgp_peers(bgp_result: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Flatten NAPALM get_bgp_neighbors() output across VRFs (preferring 'global')."""
    peers: Dict[str, Dict[str, Any]] = {}
    if not isinstance(bgp_result, dict):
        return peers
    for vrf_data in bgp_result.values():
        if not isinstance(vrf_data, dict):
            continue
        vrf_peers = vrf_data.get("peers") or {}
        if isinstance(vrf_peers, dict):
            for peer_ip, pinfo in vrf_peers.items():
                if isinstance(pinfo, dict):
                    peers[peer_ip] = pinfo
    return peers


def _check_bgp_for_host(
    nr: Nornir,
    host_name: str,
    baseline_peers: Set[str],
    expected_new_peers: Set[str],
    forbidden_peers: Set[str],
    wait_seconds: int,
    poll_interval: int,
) -> Dict[str, Any]:
    sub_nr = _filter_targets(nr, [host_name])
    deadline = time.monotonic() + max(0, wait_seconds)
    attempts = 0
    last_peers: Dict[str, Dict[str, Any]] = {}
    last_failures: List[str] = []

    while True:
        attempts += 1
        nr.data.reset_failed_hosts()
        agg = sub_nr.run(name="postcheck_bgp", task=napalm_get, getters=["bgp_neighbors"])
        multi = agg[host_name]
        if multi.failed:
            last_failures = [f"get_bgp_neighbors failed: {multi[0].exception}"]
            last_peers = {}
        else:
            raw = (multi[0].result or {}).get("bgp_neighbors", {})
            last_peers = _extract_bgp_peers(raw)
            failures: List[str] = []

            required_peers = sorted(baseline_peers | expected_new_peers)
            for peer_ip in required_peers:
                if peer_ip not in last_peers:
                    failures.append(f"Expected BGP peer {peer_ip} not present in get_bgp_neighbors()")
                elif not bool(last_peers[peer_ip].get("is_up")):
                    failures.append(
                        f"BGP peer {peer_ip} is NOT up (is_up={last_peers[peer_ip].get('is_up')}, "
                        f"uptime={last_peers[peer_ip].get('uptime')})"
                    )

            for peer_ip, pinfo in sorted(last_peers.items()):
                if peer_ip in forbidden_peers:
                    failures.append(f"Rolled-back BGP peer {peer_ip} is still configured")
                elif peer_ip not in required_peers and not bool(pinfo.get("is_up")):
                    msg = (
                        f"Configured BGP peer {peer_ip} is NOT up "
                        f"(is_up={pinfo.get('is_up')}, uptime={pinfo.get('uptime')})"
                    )
                    if msg not in failures:
                        failures.append(msg)

            last_failures = failures
            if not last_failures:
                break

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(poll_interval, remaining))

    peer_summary = {
        peer_ip: {
            "remote_as": pinfo.get("remote_as"),
            "is_up": bool(pinfo.get("is_up")),
            "is_enabled": bool(pinfo.get("is_enabled")),
            "uptime": pinfo.get("uptime"),
            "description": pinfo.get("description"),
        }
        for peer_ip, pinfo in sorted(last_peers.items())
    }
    return {
        "passed": len(last_failures) == 0,
        "attempts": attempts,
        "peers": peer_summary,
        "failures": last_failures,
    }


def _check_interfaces_for_host(
    nr: Nornir,
    host_name: str,
    critical_interfaces: List[str],
) -> Dict[str, Any]:
    sub_nr = _filter_targets(nr, [host_name])
    agg = sub_nr.run(name="postcheck_interfaces", task=napalm_get, getters=["interfaces"])
    multi = agg[host_name]
    if multi.failed:
        return {
            "passed": False,
            "interfaces": {},
            "failures": [f"get_interfaces failed: {multi[0].exception}"],
        }

    ifaces = (multi[0].result or {}).get("interfaces", {}) or {}
    failures: List[str] = []
    summary: Dict[str, Dict[str, Any]] = {}

    for iface_name in critical_interfaces:
        info = ifaces.get(iface_name)
        if not isinstance(info, dict):
            failures.append(f"Critical interface {iface_name} missing from get_interfaces()")
            continue
        is_up = bool(info.get("is_up"))
        is_enabled = bool(info.get("is_enabled"))
        summary[iface_name] = {"is_up": is_up, "is_enabled": is_enabled}
        if not is_up or not is_enabled:
            failures.append(
                f"Critical interface {iface_name} unhealthy (is_up={is_up}, is_enabled={is_enabled})"
            )

    return {
        "passed": len(failures) == 0,
        "interfaces": summary,
        "failures": failures,
    }


def _check_pings_for_host(
    nr: Nornir,
    host_name: str,
    ping_targets: List[str],
    count: int = 3,
) -> Dict[str, Any]:
    sub_nr = _filter_targets(nr, [host_name])
    ping_results: Dict[str, Dict[str, Any]] = {}
    failures: List[str] = []

    for dest in ping_targets:
        nr.data.reset_failed_hosts()
        agg = sub_nr.run(
            name=f"postcheck_ping_{dest}",
            task=napalm_ping,
            dest=dest,
            count=count,
        )
        multi = agg.get(host_name)
        if multi is None or multi.failed:
            err_str = str(multi[0].exception) if multi is not None else "ping task skipped"
            ping_results[dest] = {"passed": False, "error": err_str}
            failures.append(f"ping {dest} failed: {err_str}")
            continue

        raw = multi[0].result or {}
        if "success" in raw and isinstance(raw["success"], dict):
            s = raw["success"]
            sent = int(s.get("probes_sent", count) or 0)
            loss = int(s.get("packet_loss", sent) or 0)
            received = max(0, sent - loss)
            passed = received > 0
            ping_results[dest] = {
                "passed": passed,
                "probes_sent": sent,
                "packet_loss": loss,
                "rtt_avg": s.get("rtt_avg"),
            }
            if not passed:
                failures.append(f"ping {dest}: 100% packet loss ({sent} sent)")
        else:
            err_msg = str(raw.get("error", raw))
            ping_results[dest] = {"passed": False, "error": err_msg}
            failures.append(f"ping {dest} error: {err_msg}")

    return {
        "passed": len(failures) == 0,
        "targets": ping_results,
        "failures": failures,
    }


def run_post_checks(
    nr: Nornir,
    targets: List[str],
    expected_new_peers_by_host: Optional[Dict[str, List[str]]] = None,
    forbidden_peers_by_host: Optional[Dict[str, List[str]]] = None,
    bgp_wait_seconds: int = 30,
    poll_interval: int = 5,
) -> Dict[str, Any]:
    """Run real Nornir NAPALM post-checks (BGP neighbors, interfaces, ping) on target hosts."""
    expected_new_peers_by_host = expected_new_peers_by_host or {}
    forbidden_peers_by_host = forbidden_peers_by_host or {}

    per_host: Dict[str, Dict[str, Any]] = {}
    all_failures: List[str] = []

    for host_name in targets:
        host = nr.inventory.hosts[host_name]
        baseline_peers = set((host.data.get("baseline_bgp_peers") or {}).keys())
        expected_new = set(expected_new_peers_by_host.get(host_name, []))
        forbidden = set(forbidden_peers_by_host.get(host_name, []))
        critical_ifaces = list(host.data.get("critical_interfaces") or ["eth0", "eth1", "eth2", "eth3"])

        ping_targets: List[str] = []
        for ip in host.data.get("ping_targets_baseline") or []:
            if ip not in ping_targets:
                ping_targets.append(ip)
        peer_test_ips = host.data.get("peer_test_ips") or {}
        for new_peer in sorted(expected_new):
            for ip in peer_test_ips.get(new_peer, [new_peer]):
                if ip not in ping_targets:
                    ping_targets.append(ip)

        bgp_res = _check_bgp_for_host(
            nr=nr,
            host_name=host_name,
            baseline_peers=baseline_peers,
            expected_new_peers=expected_new,
            forbidden_peers=forbidden,
            wait_seconds=bgp_wait_seconds,
            poll_interval=poll_interval,
        )
        iface_res = _check_interfaces_for_host(
            nr=nr,
            host_name=host_name,
            critical_interfaces=critical_ifaces,
        )
        ping_res = _check_pings_for_host(
            nr=nr,
            host_name=host_name,
            ping_targets=ping_targets,
        )

        host_failures = (
            [f"[{host_name}][BGP] {f}" for f in bgp_res["failures"]]
            + [f"[{host_name}][IFACE] {f}" for f in iface_res["failures"]]
            + [f"[{host_name}][PING] {f}" for f in ping_res["failures"]]
        )
        all_failures.extend(host_failures)

        per_host[host_name] = {
            "passed": len(host_failures) == 0,
            "bgp": bgp_res,
            "interfaces": iface_res,
            "ping": ping_res,
            "failures": host_failures,
        }

    return {
        "all_passed": len(all_failures) == 0,
        "hosts": per_host,
        "failures": all_failures,
    }
