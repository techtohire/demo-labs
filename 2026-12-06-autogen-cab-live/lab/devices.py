"""Simulated IOS-XE core switches and dynamic 5-rule CAB compliance checker."""

from __future__ import annotations

import copy
import ipaddress
import json
import re
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SWITCHES_PATH = REPO_ROOT / "testdata" / "switches.json"
DEFAULT_POLICY_PATH = REPO_ROOT / "testdata" / "policy.json"


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _strip_ace_seq(line: str) -> str:
    return re.sub(r"^\d+\s+", "", _normalize_ws(line))


def _parse_ip_mask(ip_str: str, mask_str: str) -> tuple[str, str, str]:
    """Return (ip, netmask, cidr) from IOS 'ip address <ip> <mask>'."""
    iface = ipaddress.IPv4Interface(f"{ip_str}/{mask_str}")
    return str(iface.ip), str(iface.netmask), str(iface)


class SwitchLab:
    """In-memory simulated switch inventory and CAB policy compliance evaluator."""

    def __init__(
        self,
        switches_path: Path | str = DEFAULT_SWITCHES_PATH,
        policy_path: Path | str = DEFAULT_POLICY_PATH,
    ) -> None:
        self.switches_path = Path(switches_path)
        self.policy_path = Path(policy_path)
        self._baseline_data: dict[str, Any] = json.loads(
            self.switches_path.read_text(encoding="utf-8")
        )
        self.policy: dict[str, Any] = json.loads(
            self.policy_path.read_text(encoding="utf-8")
        )
        self.switches: dict[str, dict[str, Any]] = {}
        self.reset()

    def reset(self) -> dict[str, Any]:
        """Reset all switches back to baseline from testdata/switches.json."""
        self.switches = {}
        for name, sw in self._baseline_data["switches"].items():
            state = copy.deepcopy(sw)
            state["applied_configs"] = []
            state["last_rollback"] = ""
            self.switches[name] = state
        return self.get_switches()

    def list_switch_names(self) -> list[str]:
        return list(self.switches.keys())

    def get_switch(self, switch_name: str) -> dict[str, Any]:
        if switch_name not in self.switches:
            raise KeyError(f"Unknown switch: {switch_name}")
        return copy.deepcopy(self.switches[switch_name])

    def get_switches(self) -> dict[str, Any]:
        return {
            name: {
                **copy.deepcopy(sw),
                "compliance": self.compliance(name),
            }
            for name, sw in self.switches.items()
        }

    def apply_config(
        self,
        switch_name: str,
        config_text: str,
        rollback_text: str = "",
    ) -> dict[str, Any]:
        """Parse IOS-style config lines and update simulated switch state."""
        if switch_name not in self.switches:
            raise KeyError(f"Unknown switch: {switch_name}")

        sw = self.switches[switch_name]
        mode: tuple[str, Any] | None = None

        for raw_line in config_text.splitlines():
            line = _normalize_ws(raw_line)
            if not line or line.startswith("!") or line.startswith("#"):
                continue
            low = line.lower()

            if low in ("configure terminal", "conf t", "end", "exit", "write memory", "wr"):
                if low in ("end", "exit"):
                    mode = None
                continue

            # Top-level removals
            m_no_svi = re.match(r"^no\s+interface\s+vlan\s*(\d+)$", low)
            if m_no_svi:
                svi_key = f"Vlan{int(m_no_svi.group(1))}"
                sw["svis"].pop(svi_key, None)
                mode = None
                continue

            m_no_vlan = re.match(r"^no\s+vlan\s+(\d+)$", low)
            if m_no_vlan:
                sw["vlans"].pop(str(int(m_no_vlan.group(1))), None)
                mode = None
                continue

            m_no_acl = re.match(r"^no\s+ip\s+access-list\s+extended\s+(\S+)$", line, re.IGNORECASE)
            if m_no_acl:
                acl_target = m_no_acl.group(1)
                for existing in list(sw["acls"].keys()):
                    if existing.lower() == acl_target.lower():
                        sw["acls"].pop(existing, None)
                mode = None
                continue

            # Top-level section headers
            m_vlan = re.match(r"^vlan\s+(\d+)$", low)
            if m_vlan:
                vid = int(m_vlan.group(1))
                vid_key = str(vid)
                sw["vlans"].setdefault(
                    vid_key,
                    {"id": vid, "name": f"VLAN{vid:04d}", "state": "active"},
                )
                mode = ("vlan", vid_key)
                continue

            m_svi = re.match(r"^interface\s+vlan\s*(\d+)$", low)
            if m_svi:
                vid = int(m_svi.group(1))
                svi_key = f"Vlan{vid}"
                sw["svis"].setdefault(
                    svi_key,
                    {
                        "vlan_id": vid,
                        "description": "",
                        "ip_address": None,
                        "netmask": None,
                        "cidr": None,
                        "acl_in": None,
                        "acl_out": None,
                        "shutdown": False,
                    },
                )
                mode = ("svi", svi_key)
                continue

            m_acl = re.match(r"^ip\s+access-list\s+extended\s+(\S+)$", line, re.IGNORECASE)
            if m_acl:
                acl_name = m_acl.group(1)
                # Replace entries if re-declaring an ACL so re-application is idempotent
                sw["acls"][acl_name] = []
                mode = ("acl", acl_name)
                continue

            # Sub-mode lines
            if mode is None:
                continue

            kind, key = mode
            if kind == "vlan":
                m_name = re.match(r"^name\s+(.+)$", line, re.IGNORECASE)
                if m_name:
                    sw["vlans"][key]["name"] = m_name.group(1).strip()

            elif kind == "svi":
                svi = sw["svis"][key]
                m_desc = re.match(r"^description\s+(.+)$", line, re.IGNORECASE)
                if m_desc:
                    svi["description"] = m_desc.group(1).strip()
                    continue

                m_ip = re.match(
                    r"^ip\s+address\s+(\d+\.\d+\.\d+\.\d+)\s+(\d+\.\d+\.\d+\.\d+)$",
                    low,
                )
                if m_ip:
                    ip_addr, netmask, cidr = _parse_ip_mask(m_ip.group(1), m_ip.group(2))
                    svi["ip_address"] = ip_addr
                    svi["netmask"] = netmask
                    svi["cidr"] = cidr
                    continue

                m_ip_cidr = re.match(r"^ip\s+address\s+(\d+\.\d+\.\d+\.\d+/\d+)$", low)
                if m_ip_cidr:
                    iface = ipaddress.IPv4Interface(m_ip_cidr.group(1))
                    svi["ip_address"] = str(iface.ip)
                    svi["netmask"] = str(iface.netmask)
                    svi["cidr"] = str(iface)
                    continue

                m_ag = re.match(
                    r"^ip\s+access-group\s+(\S+)\s+(in|out)$",
                    line,
                    re.IGNORECASE,
                )
                if m_ag:
                    acl_name = m_ag.group(1)
                    direction = m_ag.group(2).lower()
                    if direction == "in":
                        svi["acl_in"] = acl_name
                    else:
                        svi["acl_out"] = acl_name
                    continue

                if low == "no shutdown":
                    svi["shutdown"] = False
                elif low == "shutdown":
                    svi["shutdown"] = True

            elif kind == "acl":
                ace = _strip_ace_seq(line)
                if re.match(r"^(permit|deny|remark)\b", ace, re.IGNORECASE):
                    sw["acls"][key].append(ace)

        sw["applied_configs"].append(config_text)
        if rollback_text is not None:
            sw["last_rollback"] = rollback_text

        return self.compliance(switch_name)

    def compliance(self, switch_name: str) -> dict[str, Any]:
        """Evaluate all 5 CAB policy rules dynamically for switch_name."""
        if switch_name not in self.switches:
            raise KeyError(f"Unknown switch: {switch_name}")

        sw = self.switches[switch_name]
        params = self.policy["parameters"]
        min_vlan: int = int(params["guest_vlan_id_min"])
        max_vlan: int = int(params["guest_vlan_id_max"])
        guest_net_info = params["guest_subnet"]
        guest_network = ipaddress.IPv4Network(guest_net_info["cidr"], strict=False)
        guest_net_str = guest_net_info["network"]
        guest_wild_str = guest_net_info["wildcard"]
        protected_subnets: list[dict[str, Any]] = params["protected_subnets"]

        violations: list[str] = []
        checks: dict[str, bool] = {
            "R1_guest_vlan_range": False,
            "R2_acl_inbound_on_svi": False,
            "R3_logged_deny_mgmt_and_data": False,
            "R4_scoped_permit_no_any_any": False,
            "R5_concrete_rollback": False,
        }

        # Rule 1: Guest VLAN ID in 50..79 (both VLAN created and SVI present with IP in guest subnet)
        guest_vlan_id: int | None = None
        guest_svi: dict[str, Any] | None = None
        out_of_range_guest_svis: list[int] = []

        for svi_key, svi in sw["svis"].items():
            ip_str = svi.get("ip_address")
            if not ip_str:
                continue
            try:
                ip_obj = ipaddress.IPv4Address(ip_str)
            except ValueError:
                continue
            if ip_obj in guest_network:
                vid = int(svi["vlan_id"])
                if min_vlan <= vid <= max_vlan:
                    if str(vid) in sw["vlans"]:
                        guest_vlan_id = vid
                        guest_svi = svi
                    else:
                        violations.append(
                            f"R1: Guest SVI Vlan{vid} exists with IP {ip_str}, but 'vlan {vid}' is not defined."
                        )
                else:
                    out_of_range_guest_svis.append(vid)

        if guest_vlan_id is not None and not out_of_range_guest_svis:
            checks["R1_guest_vlan_range"] = True
        else:
            if out_of_range_guest_svis:
                violations.append(
                    f"R1: Guest SVI VLAN ID(s) {out_of_range_guest_svis} outside allowed range {min_vlan}-{max_vlan}."
                )
            elif guest_vlan_id is None:
                violations.append(
                    f"R1: No guest VLAN ({min_vlan}-{max_vlan}) with SVI IP in {guest_net_info['cidr']} found."
                )

        # Rule 2: Extended ACL applied inbound on guest SVI
        guest_acl_name: str | None = None
        acl_entries: list[str] = []
        if guest_svi is not None:
            acl_in = guest_svi.get("acl_in")
            if acl_in:
                # Match case-insensitively against defined ACLs
                matched_acl = next(
                    (k for k in sw["acls"] if k.lower() == acl_in.lower()),
                    None,
                )
                if matched_acl and len(sw["acls"][matched_acl]) > 0:
                    guest_acl_name = matched_acl
                    acl_entries = sw["acls"][matched_acl]
                    checks["R2_acl_inbound_on_svi"] = True
                else:
                    violations.append(
                        f"R2: Inbound ACL '{acl_in}' on Vlan{guest_vlan_id} is not defined or has no entries."
                    )
            else:
                violations.append(
                    f"R2: Guest SVI Vlan{guest_vlan_id} is missing 'ip access-group <ACL> in'."
                )
        else:
            violations.append("R2: Cannot verify inbound ACL without a valid guest SVI.")

        # Rule 3: Explicit logged denies to mgmt (198.51.100.0/24) AND corp data (192.0.2.0/24) before any permit
        if acl_entries:
            non_remark = [e for e in acl_entries if not e.lower().startswith("remark")]
            first_permit_idx = next(
                (i for i, e in enumerate(non_remark) if e.lower().startswith("permit")),
                len(non_remark),
            )
            r3_ok = True
            for sub in protected_subnets:
                net_esc = re.escape(sub["network"])
                wild_esc = re.escape(sub["wildcard"])
                src_pat = rf"(?:any|{re.escape(guest_net_str)}\s+{re.escape(guest_wild_str)})"
                deny_re = re.compile(
                    rf"^deny\s+ip\s+{src_pat}\s+{net_esc}\s+{wild_esc}\s+log\b",
                    re.IGNORECASE,
                )
                deny_idx = next(
                    (i for i, e in enumerate(non_remark) if deny_re.match(e)),
                    None,
                )
                if deny_idx is None:
                    r3_ok = False
                    violations.append(
                        f"R3: Missing logged deny rule for {sub['name']} ({sub['network']} {sub['wildcard']} log)."
                    )
                elif deny_idx > first_permit_idx:
                    r3_ok = False
                    violations.append(
                        f"R3: Logged deny for {sub['name']} ({sub['cidr']}) appears after a permit statement."
                    )
            checks["R3_logged_deny_mgmt_and_data"] = r3_ok
        else:
            violations.append("R3: No guest ACL entries to check for logged deny rules.")

        # Rule 4: No 'permit ip any any'; final permit scoped to guest subnet (203.0.113.0 0.0.0.255)
        if acl_entries:
            non_remark = [e for e in acl_entries if not e.lower().startswith("remark")]
            any_any_re = re.compile(r"^permit\s+ip\s+any\s+any\b", re.IGNORECASE)
            scoped_permit_re = re.compile(
                rf"^permit\s+ip\s+{re.escape(guest_net_str)}\s+{re.escape(guest_wild_str)}\s+\S+",
                re.IGNORECASE,
            )
            has_any_any = any(any_any_re.match(e) for e in non_remark)
            permits = [e for e in non_remark if e.lower().startswith("permit")]
            r4_ok = True
            if has_any_any:
                r4_ok = False
                violations.append("R4: Forbidden 'permit ip any any' found in guest ACL.")
            if not permits:
                r4_ok = False
                violations.append("R4: No permit statement found in guest ACL.")
            elif not scoped_permit_re.match(permits[-1]):
                r4_ok = False
                violations.append(
                    f"R4: Final permit '{permits[-1]}' is not scoped to guest subnet {guest_net_str} {guest_wild_str}."
                )
            checks["R4_scoped_permit_no_any_any"] = r4_ok
        else:
            violations.append("R4: No guest ACL entries to check permit scope.")

        # Rule 5: Concrete rollback commands removing guest SVI, VLAN, and ACL
        rollback_text = sw.get("last_rollback", "") or ""
        if guest_vlan_id is not None and guest_acl_name is not None:
            has_no_svi = bool(
                re.search(rf"\bno\s+interface\s+vlan\s*{guest_vlan_id}\b", rollback_text, re.IGNORECASE)
            )
            has_no_vlan = bool(
                re.search(rf"\bno\s+vlan\s+{guest_vlan_id}\b", rollback_text, re.IGNORECASE)
            )
            has_no_acl = bool(
                re.search(
                    rf"\bno\s+ip\s+access-list\s+extended\s+{re.escape(guest_acl_name)}\b",
                    rollback_text,
                    re.IGNORECASE,
                )
            )
            if has_no_svi and has_no_vlan and has_no_acl:
                checks["R5_concrete_rollback"] = True
            else:
                missing_rb = []
                if not has_no_svi:
                    missing_rb.append(f"no interface Vlan{guest_vlan_id}")
                if not has_no_vlan:
                    missing_rb.append(f"no vlan {guest_vlan_id}")
                if not has_no_acl:
                    missing_rb.append(f"no ip access-list extended {guest_acl_name}")
                violations.append(f"R5: Rollback missing required command(s): {', '.join(missing_rb)}.")
        else:
            violations.append(
                "R5: Cannot verify rollback commands without both a valid guest VLAN/SVI and inbound ACL."
            )

        return {
            "switch": switch_name,
            "compliance_ok": all(checks.values()) and len(violations) == 0,
            "guest_vlan_id": guest_vlan_id,
            "guest_acl_name": guest_acl_name,
            "checks": checks,
            "violations": violations,
        }


# Default module-level instance for convenient direct imports
_DEFAULT_LAB = SwitchLab()


def reset() -> dict[str, Any]:
    return _DEFAULT_LAB.reset()


def get_switches() -> dict[str, Any]:
    return _DEFAULT_LAB.get_switches()


def apply_config(
    switch_name: str,
    config_text: str,
    rollback_text: str = "",
) -> dict[str, Any]:
    return _DEFAULT_LAB.apply_config(switch_name, config_text, rollback_text)


def compliance(switch_name: str) -> dict[str, Any]:
    return _DEFAULT_LAB.compliance(switch_name)
