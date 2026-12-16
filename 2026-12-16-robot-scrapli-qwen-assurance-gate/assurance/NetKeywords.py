"""Robot Framework keyword library built on Scrapli for real network devices.

Provides declarative assurance keywords for VyOS 1.5 routers (`scrapli-community`
`vyos_vyos` platform), Ubuntu/FRR core routers (`GenericDriver` + `vtysh`), and
Linux client hosts (`GenericDriver`), all over Paramiko SSH so execution works
reliably in non-interactive CI hooks without a controlling TTY.
"""

from __future__ import annotations

import atexit
import ipaddress
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from robot.api import logger
from robot.api.deco import keyword, library
from scrapli import Scrapli
from scrapli.driver import GenericDriver
from scrapli.exceptions import ScrapliException


DEFAULT_INVENTORY = Path(__file__).resolve().parent / "inventory.yaml"
LINUX_PROMPT_PATTERN = r"^[\w.\-]+@[\w.\-]+:[^\r\n]*[\$#]\s*$"
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


@library(scope="GLOBAL", version="1.0.0", auto_keywords=False)
class NetKeywords:
    """Scrapli-backed Robot Framework assurance library for VyOS, FRR, and Linux."""

    def __init__(self, inventory_path: Optional[str] = None) -> None:
        self.ROBOT_LIBRARY_LISTENER = self
        path = Path(
            inventory_path
            or os.environ.get("RF_INVENTORY_PATH")
            or os.environ.get("RF_INVENTORY")
            or DEFAULT_INVENTORY
        )
        self._inventory_path = path
        self._defaults, self._devices = self._load_inventory(path)
        self._conns: Dict[str, Any] = {}
        self._key_usable: Optional[bool] = None
        atexit.register(self._close_all)

    # ------------------------------------------------------------------
    # Robot listener hook & connection management (private, not keywords)
    # ------------------------------------------------------------------

    def _close(self) -> None:
        """Robot Framework v3 listener hook called at end of execution."""
        self._close_all()

    def _close_all(self) -> None:
        for name, conn in list(self._conns.items()):
            try:
                conn.close()
            except Exception:
                pass
            self._conns.pop(name, None)

    @staticmethod
    def _load_inventory(path: Path) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
        if not path.is_file():
            raise FileNotFoundError(f"Inventory file not found: {path}")
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        defaults = dict(raw.get("defaults") or {})
        devices = dict(raw.get("devices") or {})
        return defaults, devices

    def _get_device_spec(self, device: str) -> Dict[str, Any]:
        if device not in self._devices:
            valid = ", ".join(sorted(self._devices.keys()))
            raise AssertionError(
                f"Unknown device '{device}'. Valid inventory devices: {valid}"
            )
        spec = dict(self._defaults)
        spec.update(self._devices[device])
        return spec

    def _build_connection(self, device: str, use_key: bool = True) -> Any:
        spec = self._get_device_spec(device)
        platform = str(spec["platform"])
        key_path = os.environ.get("RF_SSH_KEY") or spec.get("ssh_private_key") or ""
        password = (
            os.environ.get("LAB_DEVICE_PASSWORD")
            or os.environ.get("VYOS_LAB_PASSWORD")
            or spec.get("password")
            or ""
        )

        common_kwargs: Dict[str, Any] = {
            "host": str(spec["host"]),
            "port": int(spec.get("port", 22)),
            "auth_username": str(spec["username"]),
            "auth_password": str(password),
            "auth_strict_key": False,
            "ssh_config_file": False,
            "transport": str(spec.get("transport", "paramiko")),
            "timeout_socket": int(spec.get("timeout_socket", 15)),
            "timeout_transport": int(spec.get("timeout_transport", 20)),
            "timeout_ops": int(spec.get("timeout_ops", 30)),
        }
        if use_key and key_path and os.path.isfile(key_path):
            common_kwargs["auth_private_key"] = key_path

        if platform == "vyos_vyos":
            return Scrapli(platform="vyos_vyos", **common_kwargs)
        if platform in ("frr_linux", "linux"):
            return GenericDriver(
                comms_prompt_pattern=LINUX_PROMPT_PATTERN,
                **common_kwargs,
            )
        raise AssertionError(
            f"Unsupported platform '{platform}' for device '{device}'."
        )

    def _get_connection(self, device: str) -> Any:
        conn = self._conns.get(device)
        if conn is not None:
            try:
                if conn.isalive():
                    return conn
            except Exception:
                pass
            try:
                conn.close()
            except Exception:
                pass
            self._conns.pop(device, None)

        spec = self._get_device_spec(device)
        last_exc: Optional[Exception] = None
        attempts = (False,) if self._key_usable is False else (True, False)
        for use_key in attempts:
            conn = self._build_connection(device, use_key=use_key)
            try:
                conn.open()
                if use_key:
                    self._key_usable = True
                self._conns[device] = conn
                return conn
            except Exception as exc:
                last_exc = exc
                try:
                    conn.close()
                except Exception:
                    pass
                if use_key and any(
                    tok in str(exc).lower()
                    for tok in ("key", "rsa", "auth", "private", "openssh")
                ):
                    self._key_usable = False
                if not use_key:
                    break
        raise AssertionError(
            f"SSH connection failed to {device} ({spec['host']}:{spec.get('port', 22)} "
            f"as {spec['username']}): {last_exc}"
        )

    def _send_command(
        self,
        device: str,
        command: str,
        timeout_ops: Optional[int] = None,
    ) -> str:
        spec = self._get_device_spec(device)
        last_exc: Optional[Exception] = None
        for attempt in range(2):
            conn = self._get_connection(device)
            try:
                kwargs: Dict[str, Any] = {}
                if timeout_ops is not None:
                    kwargs["timeout_ops"] = timeout_ops
                resp = conn.send_command(command, **kwargs)
                output = ANSI_ESCAPE_RE.sub("", resp.result or "")
                logger.info(
                    f"[{device} ({spec['host']})] $ {command}\n{output.strip()}"
                )
                return output
            except (ScrapliException, OSError, EOFError) as exc:
                last_exc = exc
                try:
                    conn.close()
                except Exception:
                    pass
                self._conns.pop(device, None)
                if attempt == 1:
                    break
        raise AssertionError(
            f"Command '{command}' failed on {device} ({spec['host']}): {last_exc}"
        )

    @staticmethod
    def _clean_output(text: str, max_chars: int = 1500) -> str:
        cleaned = text.strip()
        if len(cleaned) > max_chars:
            return cleaned[:max_chars] + "\n...[truncated]"
        return cleaned

    @staticmethod
    def _extract_json(text: str) -> Any:
        stripped = text.strip()
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            # Handle occasional banner/warning text before JSON payload
            start_obj = stripped.find("{")
            start_arr = stripped.find("[")
            starts = [i for i in (start_obj, start_arr) if i != -1]
            if not starts:
                raise
            start = min(starts)
            return json.loads(stripped[start:])

    @staticmethod
    def _parse_ospf_text(output: str, neighbor_router_id: str) -> Tuple[bool, str]:
        for raw in output.splitlines():
            line = raw.strip()
            if not line:
                continue
            parts = line.split()
            if parts and parts[0] == neighbor_router_id:
                match = re.search(r"\b(Full(?:/\S+)?)\b", line, flags=re.IGNORECASE)
                if match:
                    return True, match.group(1)
                return False, f"found neighbor line but state is not Full: {line}"
        return False, f"neighbor {neighbor_router_id} not present in OSPF neighbor table"

    @staticmethod
    def _parse_vyos_bgp_summary(
        output: str, peer_ip: str
    ) -> Tuple[bool, Optional[int], str]:
        """Parse VyOS/FRR `show bgp ipv4 unicast summary` table for a peer row."""
        for raw in output.splitlines():
            line = raw.strip()
            if not line:
                continue
            parts = line.split()
            if parts and parts[0] == peer_ip:
                # Neighbor V AS MsgRcvd MsgSent TblVer InQ OutQ Up/Down State/PfxRcd [PfxSnt Desc]
                if len(parts) < 10:
                    return False, None, f"unexpected BGP summary row format: {line}"
                state_col = parts[9]
                if state_col.isdigit():
                    return True, int(state_col), f"Established (pfxRcd={state_col})"
                # Capture multi-token states like "Idle (Admin)"
                state_detail = " ".join(parts[9:11]) if len(parts) > 10 and parts[10].startswith("(") else state_col
                return False, None, f"state={state_detail}"
        return False, None, f"peer {peer_ip} not found in BGP summary"

    @staticmethod
    def _parse_ssh_listeners(output: str) -> List[str]:
        """Extract local IP addresses from `ss -tlnH 'sport = :22'` output."""
        addresses: List[str] = []
        for raw in output.splitlines():
            line = raw.strip()
            if not line or line.startswith("State"):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            state = parts[0].upper()
            if state != "LISTEN":
                continue
            local = parts[3]
            if not local.endswith(":22"):
                continue
            addr = local[:-3]
            # Strip optional interface scope suffix (e.g. 10.20.0.1%eth0)
            if "%" in addr:
                addr = addr.split("%", 1)[0]
            addresses.append(addr)
        return addresses

    # ------------------------------------------------------------------
    # Public Robot Framework Keywords (ONLY these 5 are exposed via libdoc)
    # ------------------------------------------------------------------

    @keyword("OSPF Neighbor Should Be Full")
    def ospf_neighbor_should_be_full(
        self, device: str, neighbor_router_id: str
    ) -> None:
        """Verify that ``device`` has an OSPF neighbor in FULL state.

        Arguments:
        - ``device``: Inventory device name (``vyos-r1`` or ``frr-core``).
        - ``neighbor_router_id``: Expected OSPF neighbor router ID (e.g. ``10.255.0.2``).

        Example:
        | OSPF Neighbor Should Be Full | vyos-r1 | 10.255.0.2 |
        """
        spec = self._get_device_spec(device)
        platform = spec["platform"]

        if platform == "frr_linux":
            out = self._send_command(
                device, 'sudo vtysh -c "show ip ospf neighbor json"'
            )
            try:
                data = self._extract_json(out)
            except json.JSONDecodeError:
                out_text = self._send_command(
                    device, 'sudo vtysh -c "show ip ospf neighbor"'
                )
                ok, detail = self._parse_ospf_text(out_text, neighbor_router_id)
                if ok:
                    logger.info(
                        f"PASS: {device} OSPF neighbor {neighbor_router_id} is {detail}"
                    )
                    return
                raise AssertionError(
                    f"OSPF neighbor {neighbor_router_id} on {device} is NOT Full "
                    f"({detail}).\nCLI output:\n{self._clean_output(out_text)}"
                )

            neighbors: Dict[str, Any] = {}
            if isinstance(data, dict):
                raw_neighbors = data.get("neighbors")
                if raw_neighbors is None and isinstance(data.get("default"), dict):
                    raw_neighbors = data["default"].get("neighbors")
                if isinstance(raw_neighbors, dict):
                    neighbors = raw_neighbors

            entries = neighbors.get(neighbor_router_id) or []
            if isinstance(entries, dict):
                entries = [entries]
            states = [
                str(e.get("state", ""))
                for e in entries
                if isinstance(e, dict)
            ]
            if any("full" in s.lower() for s in states):
                logger.info(
                    f"PASS: {device} OSPF neighbor {neighbor_router_id} is {states}"
                )
                return
            raise AssertionError(
                f"OSPF neighbor {neighbor_router_id} on {device} is NOT Full "
                f"(observed states: {states or 'none'}).\n"
                f"CLI output:\n{self._clean_output(out)}"
            )

        elif platform == "vyos_vyos":
            out = self._send_command(device, "show ip ospf neighbor")
            ok, detail = self._parse_ospf_text(out, neighbor_router_id)
            if ok:
                logger.info(
                    f"PASS: {device} OSPF neighbor {neighbor_router_id} is {detail}"
                )
                return
            raise AssertionError(
                f"OSPF neighbor {neighbor_router_id} on {device} is NOT Full "
                f"({detail}).\nCLI output:\n{self._clean_output(out)}"
            )

        else:
            raise AssertionError(
                f"OSPF Neighbor Should Be Full is not supported on platform "
                f"'{platform}' ({device})."
            )

    @keyword("BGP Peer Should Be Established With Min Prefixes")
    def bgp_peer_should_be_established_with_min_prefixes(
        self, device: str, peer_ip: str, min_prefixes: int
    ) -> None:
        """Verify that ``device`` has an Established eBGP peer receiving at least ``min_prefixes``.

        Arguments:
        - ``device``: Inventory device name (``frr-core`` or ``vyos-r2``).
        - ``peer_ip``: BGP neighbor IPv4 address (e.g. ``10.23.0.2``).
        - ``min_prefixes``: Minimum integer number of IPv4 unicast prefixes received.

        Example:
        | BGP Peer Should Be Established With Min Prefixes | frr-core | 10.23.0.2 | 2 |
        """
        spec = self._get_device_spec(device)
        platform = spec["platform"]
        min_pfx = int(min_prefixes)

        if platform == "frr_linux":
            out = self._send_command(
                device, 'sudo vtysh -c "show bgp ipv4 unicast summary json"'
            )
            try:
                data = self._extract_json(out)
            except json.JSONDecodeError as exc:
                raise AssertionError(
                    f"Failed to parse BGP JSON on {device}: {exc}\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )

            peers = None
            if isinstance(data, dict):
                if isinstance(data.get("ipv4Unicast"), dict):
                    peers = data["ipv4Unicast"].get("peers")
                elif "peers" in data:
                    peers = data.get("peers")

            if not isinstance(peers, dict) or peer_ip not in peers:
                raise AssertionError(
                    f"BGP peer {peer_ip} not found on {device}.\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )

            peer = peers[peer_ip]
            state = str(peer.get("state", "unknown"))
            pfx_rcd = int(peer.get("pfxRcd", peer.get("prefixReceivedCount", 0)))
            if state != "Established":
                raise AssertionError(
                    f"BGP peer {peer_ip} on {device} is NOT Established "
                    f"(observed state={state}, pfxRcd={pfx_rcd}, expected >= {min_pfx}).\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )
            if pfx_rcd < min_pfx:
                raise AssertionError(
                    f"BGP peer {peer_ip} on {device} is Established but received "
                    f"only {pfx_rcd} prefix(es), expected at least {min_pfx}.\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )
            logger.info(
                f"PASS: {device} BGP peer {peer_ip} state={state} pfxRcd={pfx_rcd} (>= {min_pfx})"
            )

        elif platform == "vyos_vyos":
            out = self._send_command(device, "show bgp summary")
            established, pfx_rcd, detail = self._parse_vyos_bgp_summary(out, peer_ip)
            if not established or pfx_rcd is None:
                raise AssertionError(
                    f"BGP peer {peer_ip} on {device} is NOT Established ({detail}; "
                    f"expected Established with >= {min_pfx} prefixes).\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )
            if pfx_rcd < min_pfx:
                raise AssertionError(
                    f"BGP peer {peer_ip} on {device} is Established but received "
                    f"only {pfx_rcd} prefix(es), expected at least {min_pfx}.\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )
            logger.info(
                f"PASS: {device} BGP peer {peer_ip} {detail} (>= {min_pfx})"
            )

        else:
            raise AssertionError(
                f"BGP Peer Should Be Established With Min Prefixes is not supported "
                f"on platform '{platform}' ({device})."
            )

    @keyword("Route Should Be Present")
    def route_should_be_present(self, device: str, prefix: str) -> None:
        """Verify that ``device`` has an active IPv4 route for exact ``prefix``.

        Arguments:
        - ``device``: Inventory device name (``vyos-r1``, ``frr-core``, or ``vyos-r2``).
        - ``prefix``: IPv4 CIDR prefix (e.g. ``198.51.100.0/24`` or ``10.255.0.3/32``).

        Example:
        | Route Should Be Present | vyos-r1 | 198.51.100.0/24 |
        """
        spec = self._get_device_spec(device)
        platform = spec["platform"]
        net = ipaddress.ip_network(prefix.strip(), strict=False)
        canonical_prefix = str(net)

        if platform == "frr_linux":
            out = self._send_command(
                device, f'sudo vtysh -c "show ip route {canonical_prefix} json"'
            )
            try:
                data = self._extract_json(out)
            except json.JSONDecodeError as exc:
                raise AssertionError(
                    f"Failed to parse route JSON for {canonical_prefix} on {device}: {exc}\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )

            entries = data.get(canonical_prefix) if isinstance(data, dict) else None
            if not entries:
                table_out = self._send_command(
                    device, 'sudo vtysh -c "show ip route"'
                )
                raise AssertionError(
                    f"Expected route {canonical_prefix} is MISSING from {device} routing table.\n"
                    f"Routing table:\n{self._clean_output(table_out)}"
                )
            active = [
                e for e in entries
                if isinstance(e, dict)
                and (e.get("installed") or e.get("selected") or e.get("nexthops"))
            ]
            if not active:
                raise AssertionError(
                    f"Route {canonical_prefix} on {device} has no active/installed entry.\n"
                    f"CLI output:\n{self._clean_output(out)}"
                )
            protocols = sorted({str(e.get("protocol", "unknown")) for e in active})
            logger.info(
                f"PASS: {device} has active route {canonical_prefix} via {protocols}"
            )

        elif platform == "vyos_vyos":
            out = self._send_command(device, f"show ip route {canonical_prefix}")
            has_entry = f"Routing entry for {canonical_prefix}" in out
            not_in_table = "Network not in table" in out
            has_nexthop = (
                "*" in out or "directly connected" in out or "via " in out
            )
            if not_in_table or not has_entry or not has_nexthop:
                table_out = self._send_command(device, "show ip route")
                raise AssertionError(
                    f"Expected route {canonical_prefix} is MISSING or inactive on {device}.\n"
                    f"Query output:\n{self._clean_output(out, 600)}\n"
                    f"Routing table:\n{self._clean_output(table_out, 1000)}"
                )
            logger.info(f"PASS: {device} has active route {canonical_prefix}")

        else:
            raise AssertionError(
                f"Route Should Be Present is not supported on platform "
                f"'{platform}' ({device})."
            )

    @keyword("Ping From Device Should Succeed")
    def ping_from_device_should_succeed(
        self, device: str, target_ip: str, count: int = 3
    ) -> None:
        """Run an ICMP ping from ``device`` to ``target_ip`` and assert 0% packet loss.

        Arguments:
        - ``device``: Inventory device name (``vyos-r1``, ``frr-core``, ``vyos-r2``, or ``client1``).
        - ``target_ip``: Destination IPv4 address (e.g. ``198.51.100.1``).
        - ``count``: Optional number of ICMP echo requests (default ``3``).

        Example:
        | Ping From Device Should Succeed | client1 | 198.51.100.1 | 3 |
        """
        spec = self._get_device_spec(device)
        platform = spec["platform"]
        pkt_count = int(count)
        if pkt_count < 1:
            raise AssertionError(f"Ping count must be >= 1, got {pkt_count}")

        timeout_ops = max(30, pkt_count * 5 + 15)
        if platform == "vyos_vyos":
            cmd = f"ping {target_ip} count {pkt_count}"
        else:
            cmd = f"ping -c {pkt_count} -W 2 {target_ip}"

        out = self._send_command(device, cmd, timeout_ops=timeout_ops)
        match = re.search(
            r"(\d+)\s+packets transmitted,\s+(\d+)\s+(?:packets\s+)?received,"
            r".*?(\d+(?:\.\d+)?)%\s+packet loss",
            out,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not match:
            raise AssertionError(
                f"Ping from {device} to {target_ip} did not return a valid summary.\n"
                f"CLI output:\n{self._clean_output(out)}"
            )

        tx = int(match.group(1))
        rx = int(match.group(2))
        loss = float(match.group(3))
        if rx < pkt_count or loss > 0.0:
            raise AssertionError(
                f"Ping from {device} to {target_ip} FAILED "
                f"({tx} transmitted, {rx} received, {loss}% packet loss).\n"
                f"CLI output:\n{self._clean_output(out)}"
            )
        logger.info(
            f"PASS: ping from {device} to {target_ip} succeeded "
            f"({rx}/{tx} received, {loss}% loss)"
        )

    @keyword("SSH Listen Address Should Be Only")
    def ssh_listen_address_should_be_only(
        self, device: str, expected_ip: str
    ) -> None:
        """Verify that SSH (TCP port 22) on ``device`` listens ONLY on ``expected_ip``.

        Arguments:
        - ``device``: Inventory device name (``vyos-r1``, ``frr-core``, or ``vyos-r2``).
        - ``expected_ip``: Sole allowed management IPv4 address (e.g. ``10.20.0.1``).

        Example:
        | SSH Listen Address Should Be Only | vyos-r1 | 10.20.0.1 |
        """
        expected = expected_ip.strip()
        # Validate IP address syntax early
        ipaddress.ip_address(expected)

        out = self._send_command(device, "ss -tlnH 'sport = :22'")
        listeners = self._parse_ssh_listeners(out)
        if not listeners:
            # Fallback if older ss lacks -H or filter quoting differs
            out = self._send_command(device, "ss -tln")
            listeners = self._parse_ssh_listeners(out)

        if not listeners:
            raise AssertionError(
                f"No TCP port 22 SSH listeners found on {device} "
                f"(expected only {expected}:22).\n"
                f"CLI output:\n{self._clean_output(out)}"
            )

        unique_addrs = sorted(set(listeners))
        if unique_addrs != [expected]:
            raise AssertionError(
                f"SSH on {device} is NOT restricted exclusively to {expected}:22 "
                f"(observed listening addresses: {unique_addrs}).\n"
                f"CLI output:\n{self._clean_output(out)}"
            )
        logger.info(
            f"PASS: SSH on {device} listens exclusively on {expected}:22"
        )
