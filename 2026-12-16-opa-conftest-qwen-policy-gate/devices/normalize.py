#!/usr/bin/env python3
"""
Normalized router configuration schema builder for OPA / Conftest policy evaluation.

Produces the exact shared schema (schema_version "1.0") from:
  1. Live VyOS 1.5 JSON (`show configuration json`) -> normalize_vyos_json()
  2. Offline VyOS 1.5 `.set` command files (CI gate) -> normalize_vyos_set_commands()
  3. Live FRR (`vtysh -c "show running-config"`) + host probe dict OR
     offline `frr.conf` + `host.json` (CI gate) -> normalize_frr_config()

CLI usage (called by CI pre-receive hook):
  python3 devices/normalize.py --repo-dir <dir> --out-dir <dir>
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SCHEMA_VERSION = "1.0"

# Default device metadata matching topology/addressing.md
DEFAULT_DEVICE_META: Dict[str, Dict[str, Any]] = {
    "vyos-r1": {
        "platform": "vyos",
        "role": "branch-edge",
        "management_ip": "10.20.0.1",
        "wan_interface": "eth1",
    },
    "frr-core": {
        "platform": "frr",
        "role": "core",
        "management_ip": "10.12.0.2",
        "wan_interface": None,
    },
    "vyos-r2": {
        "platform": "vyos",
        "role": "far-edge",
        "management_ip": "10.23.0.2",
        "wan_interface": "eth1",
    },
}

# VyOS set-path patterns that represent multi-value leaf lists in `show configuration json`.
# '*' matches any single token (e.g., rule id or area id).
VYOS_MULTIVALUE_PATTERNS: List[Tuple[str, ...]] = [
    ("service", "ssh", "listen-address"),
    ("service", "https", "listen-address"),
    ("service", "https", "allow-client", "address"),
    ("firewall", "ipv4", "input", "filter", "rule", "*", "state"),
    ("firewall", "ipv4", "forward", "filter", "rule", "*", "state"),
    ("protocols", "ospf", "area", "*", "network"),
    ("protocols", "ospf", "passive-interface"),
    ("protocols", "bgp", "address-family", "ipv4-unicast", "network"),
]

# VyOS set-path patterns that are valueless leaves or tag-only nodes (become empty dict `{}`).
VYOS_VALUELESS_PATTERNS: List[Tuple[str, ...]] = [
    ("service", "ssh", "disable-password-authentication"),
    ("service", "telnet"),
    ("service", "https"),
    ("service", "ntp", "server", "*"),
    ("system", "ntp", "server", "*"),
    ("protocols", "ospf", "interface", "*", "passive"),
    ("protocols", "ospf", "interface", "*", "passive", "disable"),
]


def _match_pattern(tokens: Tuple[str, ...], patterns: List[Tuple[str, ...]]) -> bool:
    for pat in patterns:
        if len(pat) != len(tokens):
            continue
        if all(p == "*" or p == t for p, t in zip(pat, tokens)):
            return True
    return False


def _as_str_list(val: Any) -> List[str]:
    if val is None:
        return []
    if isinstance(val, str):
        s = val.strip()
        return [s] if s else []
    if isinstance(val, list):
        return sorted({str(x).strip() for x in val if str(x).strip()})
    if isinstance(val, dict):
        return sorted({str(k).strip() for k in val.keys() if str(k).strip()})
    s = str(val).strip()
    return [s] if s else []


def _to_int_or_none(val: Any) -> Optional[int]:
    if val is None or val == "":
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _parse_vyos_rule_state(raw_state: Any) -> List[str]:
    if raw_state is None:
        return []
    if isinstance(raw_state, str):
        s = raw_state.strip().lower()
        return [s] if s else []
    if isinstance(raw_state, list):
        return sorted({str(x).strip().lower() for x in raw_state if str(x).strip()})
    if isinstance(raw_state, dict):
        out: List[str] = []
        for k, v in raw_state.items():
            if isinstance(v, str) and v.strip().lower() == "disable":
                continue
            out.append(str(k).strip().lower())
        return sorted(set(out))
    return []


def _apply_vyos_set(tree: Dict[str, Any], tokens: List[str]) -> None:
    if not tokens:
        return
    t_tuple = tuple(tokens)

    # Multi-value leaf: tokens[:-1] is the path, tokens[-1] is the appended value
    if len(tokens) >= 2 and _match_pattern(t_tuple[:-1], VYOS_MULTIVALUE_PATTERNS):
        cur = tree
        for key in tokens[:-2]:
            nxt = cur.get(key)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[key] = nxt
            cur = nxt
        leaf_key = tokens[-2]
        val = tokens[-1]
        existing = cur.get(leaf_key)
        if existing is None:
            cur[leaf_key] = [val]
        elif isinstance(existing, list):
            if val not in existing:
                existing.append(val)
        elif isinstance(existing, str):
            cur[leaf_key] = [existing] if existing == val else [existing, val]
        else:
            cur[leaf_key] = [val]
        return

    # Valueless leaf / tag-only node (e.g. `set system ntp server 10.20.0.50` or `... passive`)
    if _match_pattern(t_tuple, VYOS_VALUELESS_PATTERNS):
        cur = tree
        for key in tokens:
            nxt = cur.get(key)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[key] = nxt
            cur = nxt
        return

    # Standard leaf assignment: tokens[:-2] are dicts, tokens[-2] = tokens[-1]
    if len(tokens) == 1:
        tree.setdefault(tokens[0], {})
        return

    cur = tree
    for key in tokens[:-2]:
        nxt = cur.get(key)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[key] = nxt
        cur = nxt
    cur[tokens[-2]] = tokens[-1]


def _apply_vyos_delete(tree: Dict[str, Any], tokens: List[str]) -> None:
    if not tokens:
        return
    cur: Any = tree
    for key in tokens[:-1]:
        if not isinstance(cur, dict) or key not in cur:
            return
        cur = cur[key]
    last = tokens[-1]
    if isinstance(cur, dict) and last in cur:
        del cur[last]
    elif isinstance(cur, list) and last in cur:
        cur.remove(last)


def parse_vyos_set_to_dict(set_text: str) -> Dict[str, Any]:
    """Parse VyOS 1.5 `set` / `delete` commands into a nested dict matching `show configuration json`."""
    tree: Dict[str, Any] = {}
    for lineno, raw_line in enumerate(set_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            parts = shlex.split(line)
        except ValueError as exc:
            raise ValueError(f"Line {lineno}: failed to parse VyOS command {line!r}: {exc}") from exc
        if not parts:
            continue
        op = parts[0]
        if op == "set":
            _apply_vyos_set(tree, parts[1:])
        elif op == "delete":
            _apply_vyos_delete(tree, parts[1:])
        else:
            raise ValueError(f"Line {lineno}: unsupported VyOS config directive {op!r}")
    return tree


def normalize_vyos_json(
    device: str,
    vyos_cfg_dict: Dict[str, Any],
    role: str,
    mgmt_ip: str,
    wan_iface: Optional[str],
) -> Dict[str, Any]:
    """Normalize a VyOS 1.5 config dict (from `show configuration json`) to schema v1.0."""
    cfg = vyos_cfg_dict if isinstance(vyos_cfg_dict, dict) else {}
    service = cfg.get("service") if isinstance(cfg.get("service"), dict) else {}
    system = cfg.get("system") if isinstance(cfg.get("system"), dict) else {}
    protocols = cfg.get("protocols") if isinstance(cfg.get("protocols"), dict) else {}
    firewall = cfg.get("firewall") if isinstance(cfg.get("firewall"), dict) else {}

    # SSH
    ssh_cfg = service.get("ssh")
    ssh_enabled = isinstance(ssh_cfg, dict)
    if not isinstance(ssh_cfg, dict):
        ssh_cfg = {}
    raw_port = ssh_cfg.get("port")
    if isinstance(raw_port, list):
        raw_port = raw_port[0] if raw_port else None
    ssh_port = _to_int_or_none(raw_port) or 22
    ssh_listen = _as_str_list(ssh_cfg.get("listen-address"))
    ssh_disable_pw = "disable-password-authentication" in ssh_cfg

    # Insecure management services
    telnet_enabled = "telnet" in service
    https_cfg = service.get("https")
    http_cfg = service.get("http")
    http_api_enabled = isinstance(https_cfg, dict) and ("api" in https_cfg)
    https_listen = _as_str_list(https_cfg.get("listen-address")) if isinstance(https_cfg, dict) else []
    http_mgmt_enabled = ("http" in service) or (
        isinstance(https_cfg, dict)
        and (
            len(https_listen) == 0
            or "0.0.0.0" in https_listen
            or "::" in https_listen
            or "api" not in https_cfg
        )
    )
    if isinstance(http_cfg, dict) and "api" in http_cfg:
        http_api_enabled = True

    # Remote syslog (supports both VyOS 1.5 `system syslog remote` and legacy `system syslog host`)
    syslog_cfg = system.get("syslog") if isinstance(system.get("syslog"), dict) else {}
    remote_hosts = set(_as_str_list(syslog_cfg.get("remote")))
    remote_hosts.update(_as_str_list(syslog_cfg.get("host")))
    remote_syslog_hosts = sorted(remote_hosts)

    # NTP (VyOS 1.4/1.5 uses `service ntp server`; keep fallback to legacy `system ntp server`)
    svc_ntp = service.get("ntp") if isinstance(service.get("ntp"), dict) else {}
    sys_ntp = system.get("ntp") if isinstance(system.get("ntp"), dict) else {}
    ntp_servers = sorted(set(_as_str_list(svc_ntp.get("server"))) | set(_as_str_list(sys_ntp.get("server"))))

    # BGP
    bgp_cfg = protocols.get("bgp")
    bgp_enabled = isinstance(bgp_cfg, dict) and len(bgp_cfg) > 0
    bgp_local_as: Optional[int] = None
    bgp_neighbors: List[Dict[str, Any]] = []
    if bgp_enabled:
        bgp_local_as = _to_int_or_none(bgp_cfg.get("system-as"))
        if bgp_local_as is None:
            bgp_local_as = _to_int_or_none(bgp_cfg.get("local-as"))
        raw_neighbors = bgp_cfg.get("neighbor") if isinstance(bgp_cfg.get("neighbor"), dict) else {}
        for ip in sorted(raw_neighbors.keys()):
            ncfg = raw_neighbors[ip] if isinstance(raw_neighbors[ip], dict) else {}
            af_v4 = (
                ncfg.get("address-family", {}).get("ipv4-unicast", {})
                if isinstance(ncfg.get("address-family"), dict)
                else {}
            )
            if not isinstance(af_v4, dict):
                af_v4 = {}
            max_pfx = _to_int_or_none(af_v4.get("maximum-prefix"))
            if max_pfx is None:
                max_pfx = _to_int_or_none(ncfg.get("maximum-prefix"))
            bgp_neighbors.append(
                {
                    "ip": str(ip),
                    "remote_as": _to_int_or_none(ncfg.get("remote-as")),
                    "description": str(ncfg.get("description", "")).strip(),
                    "has_password": bool(ncfg.get("password")),
                    "maximum_prefix": max_pfx,
                }
            )

    # OSPF
    ospf_cfg = protocols.get("ospf")
    ospf_enabled = isinstance(ospf_cfg, dict) and len(ospf_cfg) > 0
    ospf_router_id: Optional[str] = None
    ospf_passive: List[str] = []
    if ospf_enabled:
        params = ospf_cfg.get("parameters") if isinstance(ospf_cfg.get("parameters"), dict) else {}
        rid = params.get("router-id")
        ospf_router_id = str(rid) if rid else None
        passive_set = set(_as_str_list(ospf_cfg.get("passive-interface")))
        ifaces = ospf_cfg.get("interface") if isinstance(ospf_cfg.get("interface"), dict) else {}
        for ifname, icfg in ifaces.items():
            if not isinstance(icfg, dict):
                continue
            if "passive" in icfg:
                p_val = icfg["passive"]
                if isinstance(p_val, dict) and "disable" in p_val:
                    continue
                passive_set.add(str(ifname))
        ospf_passive = sorted(passive_set)

    # Firewall (VyOS 1.5 `firewall ipv4 input filter`)
    if wan_iface is None:
        fw_default: Optional[str] = None
        fw_rules: List[Dict[str, Any]] = []
    else:
        inp_filter = (
            firewall.get("ipv4", {}).get("input", {}).get("filter", {})
            if isinstance(firewall.get("ipv4"), dict)
            else {}
        )
        if not isinstance(inp_filter, dict):
            inp_filter = {}
        fw_default = str(inp_filter.get("default-action", "accept")).strip().lower()
        raw_rules = inp_filter.get("rule") if isinstance(inp_filter.get("rule"), dict) else {}
        fw_rules = []
        sortable_rules: List[Tuple[int, str, Dict[str, Any]]] = []
        for rk, rv in raw_rules.items():
            if isinstance(rv, dict):
                sortable_rules.append((_to_int_or_none(rk) or 0, str(rk), rv))
        sortable_rules.sort(key=lambda item: (item[0], item[1]))
        for rule_id, _, rv in sortable_rules:
            proto = rv.get("protocol")
            fw_rules.append(
                {
                    "id": rule_id,
                    "action": str(rv.get("action", "")).strip().lower(),
                    "state": _parse_vyos_rule_state(rv.get("state")),
                    "protocol": str(proto).strip().lower() if proto is not None and str(proto).strip() else None,
                    "description": str(rv.get("description", "")).strip(),
                }
            )

    return {
        "schema_version": SCHEMA_VERSION,
        "device": device,
        "platform": "vyos",
        "role": role,
        "management_ip": mgmt_ip,
        "wan_interface": wan_iface,
        "ssh": {
            "enabled": ssh_enabled,
            "port": ssh_port,
            "listen_addresses": ssh_listen,
            "disable_password_auth": ssh_disable_pw,
        },
        "insecure_services": {
            "telnet_enabled": telnet_enabled,
            "http_api_enabled": http_api_enabled,
            "http_mgmt_enabled": http_mgmt_enabled,
        },
        "logging": {
            "remote_syslog_hosts": remote_syslog_hosts,
        },
        "ntp": {
            "servers": ntp_servers,
        },
        "bgp": {
            "enabled": bgp_enabled,
            "local_as": bgp_local_as,
            "neighbors": bgp_neighbors,
        },
        "ospf": {
            "enabled": ospf_enabled,
            "router_id": ospf_router_id,
            "passive_interfaces": ospf_passive,
        },
        "firewall": {
            "wan_input_default_action": fw_default,
            "wan_input_rules": fw_rules,
        },
    }


def normalize_vyos_set_commands(
    device: str,
    set_text: str,
    role: str,
    mgmt_ip: str,
    wan_iface: Optional[str],
) -> Dict[str, Any]:
    """Normalize VyOS 1.5 `.set` command text (offline CI rendering) to schema v1.0."""
    cfg_dict = parse_vyos_set_to_dict(set_text)
    return normalize_vyos_json(device, cfg_dict, role, mgmt_ip, wan_iface)


def normalize_frr_config(
    device: str,
    frr_conf_text: str,
    host_dict: Dict[str, Any],
) -> Dict[str, Any]:
    """Normalize FRR running-config + Ubuntu host settings to schema v1.0."""
    host = host_dict if isinstance(host_dict, dict) else {}
    meta = DEFAULT_DEVICE_META.get(device, {})
    role = str(host.get("role", meta.get("role", "core")))
    mgmt_ip = str(host.get("management_ip", meta.get("management_ip", "")))
    wan_iface = host.get("wan_interface", meta.get("wan_interface", None))

    ssh_in = host.get("ssh") if isinstance(host.get("ssh"), dict) else {}
    insec_in = host.get("insecure_services") if isinstance(host.get("insecure_services"), dict) else {}
    log_in = host.get("logging") if isinstance(host.get("logging"), dict) else {}
    ntp_in = host.get("ntp") if isinstance(host.get("ntp"), dict) else {}

    # Parse FRR config text
    bgp_enabled = False
    bgp_local_as: Optional[int] = None
    bgp_neighbors_map: Dict[str, Dict[str, Any]] = {}

    ospf_enabled = False
    ospf_router_id: Optional[str] = None
    ospf_passive_set = set()

    section: Optional[str] = None  # "bgp" | "ospf" | "iface" | None
    current_iface: Optional[str] = None

    for raw_line in frr_conf_text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("!"):
            # Top-level `!` ends a top-level stanza (indented ` !` stays inside router bgp)
            if line == "!":
                section = None
                current_iface = None
            continue

        # Top-level stanza headers (not indented)
        if not line.startswith(" "):
            m_iface = re.match(r"^interface\s+(\S+)", stripped)
            if m_iface:
                section = "iface"
                current_iface = m_iface.group(1)
                continue
            m_bgp = re.match(r"^router\s+bgp\s+(\d+)", stripped)
            if m_bgp:
                section = "bgp"
                current_iface = None
                bgp_enabled = True
                bgp_local_as = int(m_bgp.group(1))
                continue
            if re.match(r"^router\s+ospf\b", stripped):
                section = "ospf"
                current_iface = None
                ospf_enabled = True
                continue
            section = None
            current_iface = None
            continue

        if section == "iface" and current_iface:
            if re.match(r"^no\s+ip\s+ospf\s+passive\b", stripped):
                ospf_passive_set.discard(current_iface)
            elif re.match(r"^ip\s+ospf\s+passive\b", stripped):
                ospf_passive_set.add(current_iface)
            continue

        if section == "bgp":
            m_ras = re.match(r"^neighbor\s+(\S+)\s+remote-as\s+(\d+)", stripped)
            if m_ras:
                ip, ras = m_ras.group(1), int(m_ras.group(2))
                entry = bgp_neighbors_map.setdefault(
                    ip,
                    {
                        "ip": ip,
                        "remote_as": None,
                        "description": "",
                        "has_password": False,
                        "maximum_prefix": None,
                    },
                )
                entry["remote_as"] = ras
                continue

            m_desc = re.match(r"^neighbor\s+(\S+)\s+description\s+(.+)$", stripped)
            if m_desc:
                ip, desc = m_desc.group(1), m_desc.group(2).strip()
                entry = bgp_neighbors_map.setdefault(
                    ip,
                    {
                        "ip": ip,
                        "remote_as": None,
                        "description": "",
                        "has_password": False,
                        "maximum_prefix": None,
                    },
                )
                entry["description"] = desc
                continue

            m_pw = re.match(r"^neighbor\s+(\S+)\s+password\s+\S+", stripped)
            if m_pw:
                ip = m_pw.group(1)
                entry = bgp_neighbors_map.setdefault(
                    ip,
                    {
                        "ip": ip,
                        "remote_as": None,
                        "description": "",
                        "has_password": False,
                        "maximum_prefix": None,
                    },
                )
                entry["has_password"] = True
                continue

            m_mp = re.match(r"^neighbor\s+(\S+)\s+maximum-prefix\s+(\d+)", stripped)
            if m_mp:
                ip, mp = m_mp.group(1), int(m_mp.group(2))
                entry = bgp_neighbors_map.setdefault(
                    ip,
                    {
                        "ip": ip,
                        "remote_as": None,
                        "description": "",
                        "has_password": False,
                        "maximum_prefix": None,
                    },
                )
                entry["maximum_prefix"] = mp
                continue

        elif section == "ospf":
            m_rid = re.match(r"^ospf\s+router-id\s+(\S+)", stripped)
            if m_rid:
                ospf_router_id = m_rid.group(1)
                continue
            m_no_pass = re.match(r"^no\s+passive-interface\s+(\S+)", stripped)
            if m_no_pass:
                ospf_passive_set.discard(m_no_pass.group(1))
                continue
            m_pass = re.match(r"^passive-interface\s+(\S+)", stripped)
            if m_pass:
                ospf_passive_set.add(m_pass.group(1))
                continue

    bgp_neighbors = [bgp_neighbors_map[k] for k in sorted(bgp_neighbors_map.keys())]

    return {
        "schema_version": SCHEMA_VERSION,
        "device": device,
        "platform": "frr",
        "role": role,
        "management_ip": mgmt_ip,
        "wan_interface": wan_iface,
        "ssh": {
            "enabled": bool(ssh_in.get("enabled", True)),
            "port": _to_int_or_none(ssh_in.get("port")) or 22,
            "listen_addresses": _as_str_list(ssh_in.get("listen_addresses")),
            "disable_password_auth": bool(ssh_in.get("disable_password_auth", False)),
        },
        "insecure_services": {
            "telnet_enabled": bool(insec_in.get("telnet_enabled", False)),
            "http_api_enabled": bool(insec_in.get("http_api_enabled", False)),
            "http_mgmt_enabled": bool(insec_in.get("http_mgmt_enabled", False)),
        },
        "logging": {
            "remote_syslog_hosts": _as_str_list(log_in.get("remote_syslog_hosts")),
        },
        "ntp": {
            "servers": _as_str_list(ntp_in.get("servers")),
        },
        "bgp": {
            "enabled": bgp_enabled,
            "local_as": bgp_local_as,
            "neighbors": bgp_neighbors,
        },
        "ospf": {
            "enabled": ospf_enabled,
            "router_id": ospf_router_id,
            "passive_interfaces": sorted(ospf_passive_set),
        },
        "firewall": {
            "wan_input_default_action": None,
            "wan_input_rules": [],
        },
    }


def resolve_devices_root(repo_dir: Path) -> Path:
    """Support both `<repo>/devices/<configs>` and flat `<config-dir>/<configs>`."""
    sub = repo_dir / "devices"
    if sub.is_dir() and (
        (sub / "vyos-r1.set").is_file()
        or (sub / "vyos-r2.set").is_file()
        or (sub / "frr-core").is_dir()
    ):
        return sub
    return repo_dir


def render_repo_dir(repo_dir: Path, out_dir: Path) -> List[Path]:
    """Render all device configs found under `repo_dir` into normalized JSON files in `out_dir`."""
    dev_root = resolve_devices_root(repo_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []

    for vyos_name in ("vyos-r1", "vyos-r2"):
        set_file = dev_root / f"{vyos_name}.set"
        if set_file.is_file():
            meta = DEFAULT_DEVICE_META[vyos_name]
            norm = normalize_vyos_set_commands(
                device=vyos_name,
                set_text=set_file.read_text(encoding="utf-8"),
                role=meta["role"],
                mgmt_ip=meta["management_ip"],
                wan_iface=meta["wan_interface"],
            )
            dst = out_dir / f"{vyos_name}.json"
            dst.write_text(json.dumps(norm, indent=2) + "\n", encoding="utf-8")
            written.append(dst)

    frr_dir = dev_root / "frr-core"
    frr_conf = frr_dir / "frr.conf"
    if frr_conf.is_file():
        host_json_path = frr_dir / "host.json"
        host_dict: Dict[str, Any] = {}
        if host_json_path.is_file():
            host_dict = json.loads(host_json_path.read_text(encoding="utf-8"))
        norm = normalize_frr_config(
            device="frr-core",
            frr_conf_text=frr_conf.read_text(encoding="utf-8"),
            host_dict=host_dict,
        )
        dst = out_dir / "frr-core.json"
        dst.write_text(json.dumps(norm, indent=2) + "\n", encoding="utf-8")
        written.append(dst)

    if not written:
        raise FileNotFoundError(
            f"No router config files (vyos-r1.set, vyos-r2.set, frr-core/frr.conf) found under {dev_root}"
        )
    return written


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render router config files in a repository directory into normalized JSON for Conftest."
    )
    parser.add_argument(
        "--repo-dir",
        required=True,
        type=Path,
        help="Path to git tree or config directory (contains devices/ or router config files directly).",
    )
    parser.add_argument(
        "--out-dir",
        required=True,
        type=Path,
        help="Output directory where normalized *.json files will be written.",
    )
    args = parser.parse_args()

    try:
        written = render_repo_dir(args.repo_dir, args.out_dir)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for path in written:
        print(f"Rendered {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
