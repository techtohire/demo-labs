"""Netmiko-based VyOS 1.5 firewall ipv4 forward filter manager.

Manages containment rules on vyos-r1 (default 10.20.0.1) using official
VyOS 1.5 syntax (`firewall ipv4 forward filter rule <N>`).
"""

from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass
from typing import Any

warnings.filterwarnings("ignore", message=".*DSA is deprecated.*")

from netmiko import ConnectHandler

from .models import build_canonical_vyos15_commands, is_lab_ipv4

DEFAULT_VYOS_HOST = "10.20.0.1"
DEFAULT_VYOS_USER = "vyos"
DEFAULT_VYOS_PASSWORD_FALLBACK = "ChangeMe-Lab-Passw0rd"

# Matches VyOS 1.5 `show firewall ipv4 forward filter` table rows:
# Rule  Action  Protocol  Packets  Bytes  [Conditions]
_FW_ROW_RE = re.compile(
    r"^\s*(\d+|default)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)(?:\s+(.*))?$"
)
_VYOS_ERROR_MARKERS = (
    "is not valid",
    "Set failed",
    "Delete failed",
    "Commit failed",
    "Invalid command",
    "Error:",
)


class VyOSFirewallError(RuntimeError):
    """Raised when VyOS SSH, configuration, commit, or validation fails."""


@dataclass
class RuleCounter:
    """Parsed packet/byte counter for a single VyOS 1.5 firewall rule."""

    rule: str
    action: str
    protocol: str
    packets: int
    bytes: int
    conditions: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "action": self.action,
            "protocol": self.protocol,
            "packets": self.packets,
            "bytes": self.bytes,
            "conditions": self.conditions,
        }


_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")


def _clean_cli_output(text: str) -> str:
    """Strip ANSI escape sequences and normalize line endings from VyOS CLI output."""
    return _ANSI_RE.sub("", text).replace("\r", "").strip()


def parse_firewall_counters(show_output: str) -> dict[str, RuleCounter]:
    """Parse rule packet and byte counters from `show firewall ipv4 forward filter`."""
    counters: dict[str, RuleCounter] = {}
    for line in _clean_cli_output(show_output).splitlines():
        m = _FW_ROW_RE.match(line)
        if not m:
            continue
        rule_id, action, proto, pkts, byte_cnt, cond = m.groups()
        counters[rule_id] = RuleCounter(
            rule=rule_id,
            action=action,
            protocol=proto,
            packets=int(pkts),
            bytes=int(byte_cnt),
            conditions=(cond or "").strip(),
        )
    return counters


class VyOSFirewallManager:
    """SSH manager for VyOS 1.5 `firewall ipv4 forward filter` rules."""

    def __init__(
        self,
        host: str | None = None,
        username: str | None = None,
        password: str | None = None,
        port: int = 22,
        timeout: int = 30,
    ) -> None:
        self.host = host or os.environ.get("VYOS_HOST") or DEFAULT_VYOS_HOST
        self.username = username or os.environ.get("VYOS_USER") or DEFAULT_VYOS_USER
        self.password = (
            password
            or os.environ.get("LAB_DEVICE_PASSWORD")
            or DEFAULT_VYOS_PASSWORD_FALLBACK
        )
        self.port = port
        self.timeout = timeout

    def _connect(self) -> Any:
        try:
            return ConnectHandler(
                device_type="vyos",
                host=self.host,
                username=self.username,
                password=self.password,
                port=self.port,
                conn_timeout=self.timeout,
                auth_timeout=self.timeout,
                banner_timeout=self.timeout,
            )
        except Exception as exc:
            raise VyOSFirewallError(
                f"Failed to SSH to VyOS router {self.host}: {exc}"
            ) from None

    @staticmethod
    def _check_vyos_errors(output: str, phase: str) -> None:
        for marker in _VYOS_ERROR_MARKERS:
            if marker.lower() in output.lower():
                raise VyOSFirewallError(
                    f"VyOS reported an error during {phase}:\n{output.strip()}"
                )

    def show_firewall(self) -> dict[str, Any]:
        """Inspect active `firewall ipv4 forward filter` rules, counters, and config."""
        with self._connect() as conn:
            table_out = conn.send_command(
                "show firewall ipv4 forward filter",
                read_timeout=30,
            )
            cfg_out = conn.send_command(
                "show configuration commands | match 'firewall ipv4 forward filter'",
                read_timeout=30,
            )
        table_clean = _clean_cli_output(table_out)
        cfg_clean = _clean_cli_output(cfg_out)
        counters = parse_firewall_counters(table_clean)
        return {
            "host": self.host,
            "table_output": table_clean,
            "config_commands": [
                line.strip() for line in cfg_clean.splitlines() if line.strip()
            ],
            "counters": {k: v.to_dict() for k, v in counters.items()},
        }

    def get_rule_counter(self, rule_num: int) -> RuleCounter | None:
        """Fetch current packet/byte counter for a specific rule number."""
        with self._connect() as conn:
            table_out = conn.send_command(
                "show firewall ipv4 forward filter",
                read_timeout=30,
            )
        counters = parse_firewall_counters(table_out)
        return counters.get(str(rule_num))

    def apply_commands(self, commands: list[str]) -> dict[str, Any]:
        """Apply pre-validated VyOS 1.5 `set firewall ipv4 forward filter ...` commands."""
        if not commands:
            raise VyOSFirewallError("Refusing to apply empty VyOS command list.")

        for cmd in commands:
            if not cmd.strip().startswith("set firewall ipv4 forward filter rule "):
                raise VyOSFirewallError(
                    f"Refusing non-containment command: {cmd!r}"
                )

        with self._connect() as conn:
            conn.config_mode()
            try:
                cfg_out = conn.send_config_set(
                    commands,
                    enter_config_mode=False,
                    exit_config_mode=False,
                    read_timeout=30,
                )
                self._check_vyos_errors(cfg_out, "configuration")

                commit_out = conn.commit(read_timeout=60)
                self._check_vyos_errors(commit_out, "commit")

                save_out = conn.send_command(
                    "save",
                    expect_string=r"#",
                    read_timeout=60,
                )
                self._check_vyos_errors(save_out, "save")
            except Exception:
                try:
                    conn.send_command("discard", expect_string=r"#", read_timeout=20)
                except Exception:
                    pass
                raise
            finally:
                try:
                    conn.exit_config_mode()
                except Exception:
                    pass

            after_table = conn.send_command(
                "show firewall ipv4 forward filter",
                read_timeout=30,
            )

        after_clean = _clean_cli_output(after_table)
        return {
            "host": self.host,
            "applied_commands": commands,
            "config_output": _clean_cli_output(cfg_out),
            "commit_output": _clean_cli_output(commit_out),
            "save_output": _clean_cli_output(save_out),
            "firewall_table": after_clean,
            "counters": {
                k: v.to_dict()
                for k, v in parse_firewall_counters(after_clean).items()
            },
        }

    def apply_block(
        self,
        rule_num: int,
        src_ip: str,
        dst_ip: str,
        description: str | None = None,
        log: bool = True,
    ) -> dict[str, Any]:
        """Apply a canonical VyOS 1.5 drop rule blocking src_ip -> dst_ip."""
        if not (100 <= rule_num <= 199):
            raise VyOSFirewallError(
                f"Containment rule number {rule_num} must be in 100-199."
            )
        if not is_lab_ipv4(src_ip) or not is_lab_ipv4(dst_ip):
            raise VyOSFirewallError(
                f"Refusing to block non-lab IP pair: {src_ip} -> {dst_ip}"
            )
        commands = build_canonical_vyos15_commands(
            rule_num=rule_num,
            src_ip=src_ip,
            dst_ip=dst_ip,
            description=description,
            log=log,
        )
        return self.apply_commands(commands)

    def rollback_block(self, rule_num: int) -> dict[str, Any]:
        """Delete a containment rule (100-199), commit, save, and verify removal."""
        if not (100 <= rule_num <= 199):
            raise VyOSFirewallError(
                f"Refusing to delete rule {rule_num}; only containment rules 100-199 may be rolled back."
            )

        delete_cmd = f"delete firewall ipv4 forward filter rule {rule_num}"
        with self._connect() as conn:
            before_cfg = conn.send_command(
                f"show configuration commands | match 'firewall ipv4 forward filter rule {rule_num} '",
                read_timeout=30,
            )
            if not _clean_cli_output(before_cfg):
                after_table = conn.send_command(
                    "show firewall ipv4 forward filter",
                    read_timeout=30,
                )
                after_clean = _clean_cli_output(after_table)
                return {
                    "host": self.host,
                    "rule_num": rule_num,
                    "existed": False,
                    "deleted_command": delete_cmd,
                    "firewall_table": after_clean,
                    "counters": {
                        k: v.to_dict()
                        for k, v in parse_firewall_counters(after_clean).items()
                    },
                }

            conn.config_mode()
            try:
                del_out = conn.send_config_set(
                    [delete_cmd],
                    enter_config_mode=False,
                    exit_config_mode=False,
                    read_timeout=30,
                )
                self._check_vyos_errors(del_out, "delete")

                commit_out = conn.commit(read_timeout=60)
                self._check_vyos_errors(commit_out, "commit")

                save_out = conn.send_command(
                    "save",
                    expect_string=r"#",
                    read_timeout=60,
                )
                self._check_vyos_errors(save_out, "save")
            except Exception:
                try:
                    conn.send_command("discard", expect_string=r"#", read_timeout=20)
                except Exception:
                    pass
                raise
            finally:
                try:
                    conn.exit_config_mode()
                except Exception:
                    pass

            after_table = conn.send_command(
                "show firewall ipv4 forward filter",
                read_timeout=30,
            )

        after_clean = _clean_cli_output(after_table)
        return {
            "host": self.host,
            "rule_num": rule_num,
            "existed": True,
            "deleted_command": delete_cmd,
            "delete_output": _clean_cli_output(del_out),
            "commit_output": _clean_cli_output(commit_out),
            "save_output": _clean_cli_output(save_out),
            "firewall_table": after_clean,
            "counters": {
                k: v.to_dict()
                for k, v in parse_firewall_counters(after_clean).items()
            },
        }
