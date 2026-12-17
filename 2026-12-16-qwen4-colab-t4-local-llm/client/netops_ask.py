#!/usr/bin/env python3
"""Collect live read-only routing state from GNS3 routers, ask Qwen4-35B-A3B
for a JSON health verdict, and judge the model field-by-field against a
deterministic parser.

Strictly read-only: executes only `show` commands via the `ci` node against
vyos-r1, frr-core, and vyos-r2. Never prints or writes API keys, tunnel URLs,
or external hostnames.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Ensure ~/qc-lab (parent of client/) is importable whether invoked as
# `python3 client/netops_ask.py` or `python3 -m client.netops_ask`.
_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from client.llm_client import LLMClient, redact  # noqa: E402

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n(.*?)\n\s*```\s*$", re.DOTALL | re.IGNORECASE)

SEC_OSPF = "__QC_SEC_OSPF__"
SEC_BGP = "__QC_SEC_BGP__"
SEC_ROUTE = "__QC_SEC_ROUTE__"

DEVICE_ORDER = ("vyos-r1", "frr-core", "vyos-r2")

DEVICES: dict[str, dict[str, Any]] = {
    "vyos-r1": {
        "host": "10.20.0.1",
        "user": "vyos",
        "platform": "vyos",
        "role": "branch-edge",
        "router_id": "10.255.0.1",
        "local_as": None,
        "expect_ospf": True,
        "expected_ospf_neighbors": ["10.255.0.2"],
        "expect_bgp": False,
        "expected_bgp_peers": {},
        "expected_routes": ["10.255.0.2/32", "10.255.0.3/32", "198.51.100.0/24"],
    },
    "frr-core": {
        "host": "10.12.0.2",
        "user": "netops",
        "platform": "frr",
        "role": "core",
        "router_id": "10.255.0.2",
        "local_as": 65001,
        "expect_ospf": True,
        "expected_ospf_neighbors": ["10.255.0.1"],
        "expect_bgp": True,
        "expected_bgp_peers": {"10.23.0.2": {"remote_as": 65002, "min_prefixes": 2}},
        "expected_routes": [
            "10.20.0.0/24",
            "10.255.0.1/32",
            "10.255.0.3/32",
            "198.51.100.0/24",
        ],
    },
    "vyos-r2": {
        "host": "10.23.0.2",
        "user": "vyos",
        "platform": "vyos",
        "role": "far-edge",
        "router_id": "10.255.0.3",
        "local_as": 65002,
        "expect_ospf": False,
        "expected_ospf_neighbors": [],
        "expect_bgp": True,
        "expected_bgp_peers": {"10.23.0.1": {"remote_as": 65001, "min_prefixes": 4}},
        "expected_routes": ["10.20.0.0/24", "10.255.0.1/32", "10.255.0.2/32"],
    },
}


# ---------------------------------------------------------------------------
# Light-theme terminal palette (dark foregrounds only, never dark backgrounds)
# ---------------------------------------------------------------------------

class Palette:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled and not os.environ.get("NO_COLOR")

    def _wrap(self, code: str, text: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self._wrap("1", text)

    def blue(self, text: str) -> str:
        return self._wrap("1;34", text)

    def green(self, text: str) -> str:
        return self._wrap("1;32", text)

    def red(self, text: str) -> str:
        return self._wrap("1;31", text)

    def magenta(self, text: str) -> str:
        return self._wrap("35", text)


# ---------------------------------------------------------------------------
# 1. Live read-only SSH collector (demo-lab -> ci -> router)
# ---------------------------------------------------------------------------

def _read_ci_ip(ci_ip_file: Path) -> str:
    if not ci_ip_file.is_file():
        raise FileNotFoundError(f"CI address file not found: {ci_ip_file}")
    ci_ip = ci_ip_file.read_text(encoding="utf-8").strip()
    if not ci_ip:
        raise ValueError(f"CI address file is empty: {ci_ip_file}")
    return ci_ip


def _build_router_cmd(platform: str) -> str:
    if platform == "vyos":
        w = "/opt/vyatta/bin/vyatta-op-cmd-wrapper"
        return (
            f"echo {SEC_OSPF}; {w} show ip ospf neighbor 2>&1; "
            f"echo {SEC_BGP}; {w} show bgp summary 2>&1; "
            f"echo {SEC_ROUTE}; {w} show ip route 2>&1"
        )
    if platform == "frr":
        return (
            f"echo {SEC_OSPF}; sudo vtysh -c 'show ip ospf neighbor' 2>&1; "
            f"echo {SEC_BGP}; sudo vtysh -c 'show bgp ipv4 unicast summary' 2>&1; "
            f"echo {SEC_ROUTE}; sudo vtysh -c 'show ip route' 2>&1"
        )
    raise ValueError(f"Unsupported platform: {platform}")


def _split_sections(raw: str) -> dict[str, str]:
    clean = ANSI_RE.sub("", raw).replace("\r\n", "\n")
    idx_ospf = clean.find(SEC_OSPF)
    idx_bgp = clean.find(SEC_BGP)
    idx_route = clean.find(SEC_ROUTE)
    if min(idx_ospf, idx_bgp, idx_route) < 0 or not (idx_ospf < idx_bgp < idx_route):
        raise RuntimeError(
            "Failed to locate all three show-command sections in router output."
        )
    return {
        "ospf": clean[idx_ospf + len(SEC_OSPF):idx_bgp].strip(),
        "bgp": clean[idx_bgp + len(SEC_BGP):idx_route].strip(),
        "route": clean[idx_route + len(SEC_ROUTE):].strip(),
    }


def collect_device(
    name: str,
    spec: dict[str, Any],
    ci_ip: str,
    ssh_key: Path,
    timeout: int = 30,
) -> dict[str, str]:
    router_cmd = _build_router_cmd(spec["platform"])
    inner_ssh = (
        "ssh -n -i /home/netops/.ssh/id_ed25519 "
        "-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "
        "-o BatchMode=yes -o ConnectTimeout=10 -o LogLevel=ERROR "
        f"{spec['user']}@{spec['host']} "
        + json.dumps(router_cmd)
    )
    outer_cmd = [
        "ssh",
        "-n",
        "-i",
        str(ssh_key),
        "-o",
        "StrictHostKeyChecking=no",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "LogLevel=ERROR",
        f"netops@{ci_ip}",
        inner_ssh,
    ]
    proc = subprocess.run(
        outer_cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0 and SEC_ROUTE not in proc.stdout:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Read-only SSH collection failed for {name}: {err}")
    return _split_sections(proc.stdout)


def collect_all_devices(
    ci_ip_file: Path,
    ssh_key: Path,
    timeout: int = 30,
) -> tuple[dict[str, dict[str, str]], float]:
    ci_ip = _read_ci_ip(ci_ip_file)
    t0 = time.perf_counter()
    raw_by_device: dict[str, dict[str, str]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(DEVICE_ORDER)) as pool:
        futs = {
            name: pool.submit(collect_device, name, DEVICES[name], ci_ip, ssh_key, timeout)
            for name in DEVICE_ORDER
        }
        for name in DEVICE_ORDER:
            raw_by_device[name] = futs[name].result()
    elapsed = round(time.perf_counter() - t0, 3)
    return raw_by_device, elapsed


# ---------------------------------------------------------------------------
# 2. Deterministic ground-truth parser
# ---------------------------------------------------------------------------

_OSPF_ROW_RE = re.compile(
    r"^\s*(\d+\.\d+\.\d+\.\d+)\s+(\d+)\s+(\S+)\s+\S+\s+\S+\s+(\d+\.\d+\.\d+\.\d+)\s+(\S+)"
)
_BGP_ROW_RE = re.compile(
    r"^\s*(\d+\.\d+\.\d+\.\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s+(\S+)"
)
_ACTIVE_ROUTE_RE = re.compile(r"^[A-Z][A-Za-z ]*>\*\s+(\d+\.\d+\.\d+\.\d+/\d+)\b")


def parse_ospf(output: str) -> dict[str, Any]:
    lower = output.lower()
    if (
        "ospf is not enabled" in lower
        or "ospf instance not found" in lower
        or "ospf is not running" in lower
    ):
        return {"configured": False, "neighbors": []}

    neighbors: list[dict[str, Any]] = []
    for line in output.splitlines():
        m = _OSPF_ROW_RE.match(line)
        if not m:
            continue
        nbr_id, pri, state, addr, iface = m.groups()
        neighbors.append(
            {
                "neighbor_id": nbr_id,
                "priority": int(pri),
                "state": state,
                "is_full": state.lower().startswith("full"),
                "address": addr,
                "interface": iface,
            }
        )
    return {"configured": True, "neighbors": neighbors}


def parse_bgp(output: str) -> dict[str, Any]:
    lower = output.lower()
    if (
        "bgp instance not found" in lower
        or "no bgp network exists" in lower
        or "bgp is not running" in lower
    ):
        return {"configured": False, "peers": []}

    peers: list[dict[str, Any]] = []
    for line in output.splitlines():
        m = _BGP_ROW_RE.match(line)
        if not m:
            continue
        peer_ip = m.group(1)
        remote_as = int(m.group(3))
        state_pfx = m.group(10)
        if state_pfx.isdigit():
            state = "Established"
            received_prefixes = int(state_pfx)
        else:
            state = state_pfx
            received_prefixes = 0
        peers.append(
            {
                "peer_ip": peer_ip,
                "remote_as": remote_as,
                "state": state,
                "received_prefixes": received_prefixes,
            }
        )
    peers.sort(key=lambda p: p["peer_ip"])
    return {"configured": True, "peers": peers}


def parse_routes(output: str) -> list[str]:
    prefixes: set[str] = set()
    for line in output.splitlines():
        m = _ACTIVE_ROUTE_RE.match(line.strip())
        if m:
            prefixes.add(m.group(1))
    return sorted(prefixes)


def build_ground_truth(raw_by_device: dict[str, dict[str, str]]) -> dict[str, Any]:
    devices_gt: dict[str, Any] = {}
    all_problems: list[str] = []

    for name in DEVICE_ORDER:
        spec = DEVICES[name]
        raw = raw_by_device[name]
        ospf = parse_ospf(raw["ospf"])
        bgp = parse_bgp(raw["bgp"])
        active_routes = parse_routes(raw["route"])
        dev_problems: list[str] = []

        # OSPF verdict
        full_neighbors = sorted(
            n["neighbor_id"] for n in ospf["neighbors"] if n["is_full"]
        )
        if not ospf["configured"]:
            if spec["expect_ospf"]:
                ospf_status = "degraded"
                dev_problems.append(f"{name}: OSPF is not enabled/configured")
            else:
                ospf_status = "not_configured"
        else:
            non_full = [n for n in ospf["neighbors"] if not n["is_full"]]
            missing_nbrs = [
                rid for rid in spec["expected_ospf_neighbors"] if rid not in full_neighbors
            ]
            if non_full or missing_nbrs:
                ospf_status = "degraded"
                for n in non_full:
                    dev_problems.append(
                        f"{name}: OSPF neighbor {n['neighbor_id']} state is {n['state']}"
                    )
                for rid in missing_nbrs:
                    dev_problems.append(
                        f"{name}: expected OSPF Full neighbor {rid} missing"
                    )
            else:
                ospf_status = "healthy"

        # BGP verdict
        if not bgp["configured"]:
            if spec["expect_bgp"]:
                bgp_status = "degraded"
                dev_problems.append(f"{name}: BGP is not configured")
            else:
                bgp_status = "not_configured"
        else:
            peers_by_ip = {p["peer_ip"]: p for p in bgp["peers"]}
            bgp_ok = True
            for peer in bgp["peers"]:
                if peer["state"] != "Established":
                    bgp_ok = False
                    dev_problems.append(
                        f"{name}: BGP peer {peer['peer_ip']} state is {peer['state']}"
                    )
            for exp_ip, exp_info in spec["expected_bgp_peers"].items():
                p = peers_by_ip.get(exp_ip)
                if p is None:
                    bgp_ok = False
                    dev_problems.append(f"{name}: expected BGP peer {exp_ip} missing")
                else:
                    if p["state"] != "Established":
                        bgp_ok = False
                    elif p["received_prefixes"] < exp_info["min_prefixes"]:
                        bgp_ok = False
                        dev_problems.append(
                            f"{name}: BGP peer {exp_ip} received {p['received_prefixes']} "
                            f"prefixes (expected >= {exp_info['min_prefixes']})"
                        )
            bgp_status = "healthy" if bgp_ok else "degraded"

        # Route verdict
        missing_routes = [r for r in spec["expected_routes"] if r not in active_routes]
        expected_routes_present = len(missing_routes) == 0
        for mr in missing_routes:
            dev_problems.append(f"{name}: expected active route {mr} missing")

        devices_gt[name] = {
            "ospf_status": ospf_status,
            "ospf_neighbor_count": len(ospf["neighbors"]),
            "ospf_full_neighbors": full_neighbors,
            "bgp_status": bgp_status,
            "bgp_peer_count": len(bgp["peers"]),
            "bgp_peers": bgp["peers"],
            "expected_routes_present": expected_routes_present,
            "active_route_count": len(active_routes),
            "problems": dev_problems,
            "_active_routes": active_routes,
        }
        all_problems.extend(dev_problems)

    return {
        "devices": devices_gt,
        "overall_healthy": len(all_problems) == 0,
        "problems": all_problems,
    }


# ---------------------------------------------------------------------------
# 3. LLM prompt, query, and JSON extraction
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a strict network operations verification engine.
Given live read-only CLI outputs from three routers (vyos-r1, frr-core, vyos-r2),
return ONLY a single valid JSON object matching the exact schema requested.
Do not wrap the JSON in markdown fences and do not include any prose before or after the JSON."""


def build_user_prompt(raw_by_device: dict[str, dict[str, str]]) -> str:
    sections: list[str] = [
        "Analyze the live read-only show outputs below for three routers and produce a JSON health verdict.",
        "",
        "Topology design (expected operational intent):",
        "- vyos-r1 (VyOS 1.5, router-id 10.255.0.1): runs OSPF with frr-core (10.255.0.2). BGP is NOT configured on vyos-r1. Expected active routes: 10.255.0.2/32, 10.255.0.3/32, 198.51.100.0/24.",
        "- frr-core (FRR, router-id 10.255.0.2, AS 65001): runs OSPF with vyos-r1 (10.255.0.1) AND eBGP with vyos-r2 (10.23.0.2, AS 65002, >=2 received prefixes). Expected active routes: 10.20.0.0/24, 10.255.0.1/32, 10.255.0.3/32, 198.51.100.0/24.",
        "- vyos-r2 (VyOS 1.5, router-id 10.255.0.3, AS 65002): runs eBGP with frr-core (10.23.0.1, AS 65001, >=4 received prefixes). OSPF is NOT configured on vyos-r2. Expected active routes: 10.20.0.0/24, 10.255.0.1/32, 10.255.0.2/32.",
        "",
        "Parsing rules:",
        "- ospf_status / bgp_status must be one of: \"healthy\", \"degraded\", \"not_configured\".",
        "- If a protocol is intentionally not configured per the topology design above, set its status to \"not_configured\" and do NOT report it as a problem.",
        "- In `show bgp summary`, when the `State/PfxRcd` column is a number, the session state is \"Established\" and that number is `received_prefixes` (note: `PfxSnt` is sent prefixes, NOT received_prefixes).",
        "- In `show ip route`, count ONLY lines marked with `>*` (selected FIB routes) for `active_route_count`. Backup floating static routes without `>*`, duplicate non-selected OSPF/L lines without `>*`, and `inactive` BGP routes for directly connected subnets are normal and are NOT problems.",
        "- If a device has no real problems, set `problems` to an empty array `[]`.",
        "",
        "Required JSON schema (exact keys and types):",
        json.dumps(
            {
                "devices": {
                    "vyos-r1": {
                        "ospf_status": "healthy|degraded|not_configured",
                        "ospf_neighbor_count": 0,
                        "ospf_full_neighbors": ["10.255.0.2"],
                        "bgp_status": "healthy|degraded|not_configured",
                        "bgp_peer_count": 0,
                        "bgp_peers": [],
                        "expected_routes_present": True,
                        "active_route_count": 0,
                        "problems": [],
                    },
                    "frr-core": {
                        "ospf_status": "healthy|degraded|not_configured",
                        "ospf_neighbor_count": 0,
                        "ospf_full_neighbors": ["10.255.0.1"],
                        "bgp_status": "healthy|degraded|not_configured",
                        "bgp_peer_count": 0,
                        "bgp_peers": [
                            {
                                "peer_ip": "10.23.0.2",
                                "remote_as": 65002,
                                "state": "Established",
                                "received_prefixes": 0,
                            }
                        ],
                        "expected_routes_present": True,
                        "active_route_count": 0,
                        "problems": [],
                    },
                    "vyos-r2": {
                        "ospf_status": "healthy|degraded|not_configured",
                        "ospf_neighbor_count": 0,
                        "ospf_full_neighbors": [],
                        "bgp_status": "healthy|degraded|not_configured",
                        "bgp_peer_count": 0,
                        "bgp_peers": [
                            {
                                "peer_ip": "10.23.0.1",
                                "remote_as": 65001,
                                "state": "Established",
                                "received_prefixes": 0,
                            }
                        ],
                        "expected_routes_present": True,
                        "active_route_count": 0,
                        "problems": [],
                    },
                },
                "overall_healthy": True,
                "problems": [],
            },
            indent=2,
        ),
        "",
        "=== LIVE COLLECTED SHOW OUTPUTS ===",
    ]

    for name in DEVICE_ORDER:
        raw = raw_by_device[name]
        sections.extend(
            [
                f"\n--- DEVICE: {name} ---",
                "[show ip ospf neighbor]",
                raw["ospf"],
                "",
                "[show bgp summary]",
                raw["bgp"],
                "",
                "[show ip route]",
                raw["route"],
            ]
        )

    return "\n".join(sections)


def parse_model_json(raw_text: str) -> tuple[dict[str, Any] | None, bool, str | None]:
    """Strip optional markdown code fences and parse JSON.

    Returns (parsed_obj_or_none, had_fences, error_message_or_none).
    """
    text = raw_text.strip()
    had_fences = False
    m = FENCE_RE.match(text)
    if m:
        had_fences = True
        text = m.group(1).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, had_fences, f"JSONDecodeError: {exc}"

    if not isinstance(parsed, dict):
        return None, had_fences, f"Expected JSON object, got {type(parsed).__name__}"

    return parsed, had_fences, None


# ---------------------------------------------------------------------------
# 4. Deterministic scorecard (tooling judges the model field by field)
# ---------------------------------------------------------------------------

def _norm_str(val: Any) -> str:
    if val is None:
        return "<missing>"
    return str(val).strip().lower()


def _norm_str_list(val: Any) -> list[str] | Any:
    if isinstance(val, list):
        return sorted(str(x).strip() for x in val)
    return val


def _extract_peer_map(peers: Any) -> tuple[dict[str, dict[str, Any]], bool]:
    if not isinstance(peers, list):
        return {}, False
    out: dict[str, dict[str, Any]] = {}
    for item in peers:
        if isinstance(item, dict) and item.get("peer_ip") is not None:
            out[str(item["peer_ip"]).strip()] = item
    return out, True


def score_model_verdict(
    ground_truth: dict[str, Any],
    model_parsed: dict[str, Any] | None,
    parse_error: str | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def add_check(field: str, expected: Any, actual: Any, passed: bool, note: str = "") -> None:
        entry: dict[str, Any] = {
            "field": field,
            "expected": expected,
            "actual": actual,
            "pass": bool(passed),
        }
        if note:
            entry["note"] = note
        checks.append(entry)

    model_devices: dict[str, Any] = {}
    if isinstance(model_parsed, dict) and isinstance(model_parsed.get("devices"), dict):
        model_devices = model_parsed["devices"]

    for name in DEVICE_ORDER:
        gt = ground_truth["devices"][name]
        md = model_devices.get(name) if isinstance(model_devices.get(name), dict) else {}
        invalid_marker = "<INVALID_JSON>" if model_parsed is None else "<missing>"

        # 1. ospf_status
        actual_ospf_status = md.get("ospf_status", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.ospf_status",
            gt["ospf_status"],
            actual_ospf_status,
            model_parsed is not None and _norm_str(actual_ospf_status) == _norm_str(gt["ospf_status"]),
        )

        # 2. ospf_neighbor_count
        actual_ospf_cnt = md.get("ospf_neighbor_count", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.ospf_neighbor_count",
            gt["ospf_neighbor_count"],
            actual_ospf_cnt,
            model_parsed is not None
            and isinstance(actual_ospf_cnt, int)
            and not isinstance(actual_ospf_cnt, bool)
            and actual_ospf_cnt == gt["ospf_neighbor_count"],
        )

        # 3. ospf_full_neighbors
        actual_ospf_full = md.get("ospf_full_neighbors", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.ospf_full_neighbors",
            gt["ospf_full_neighbors"],
            actual_ospf_full,
            model_parsed is not None
            and isinstance(actual_ospf_full, list)
            and _norm_str_list(actual_ospf_full) == sorted(gt["ospf_full_neighbors"]),
        )

        # 4. bgp_status
        actual_bgp_status = md.get("bgp_status", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.bgp_status",
            gt["bgp_status"],
            actual_bgp_status,
            model_parsed is not None and _norm_str(actual_bgp_status) == _norm_str(gt["bgp_status"]),
        )

        # 5. bgp_peer_count
        actual_bgp_cnt = md.get("bgp_peer_count", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.bgp_peer_count",
            gt["bgp_peer_count"],
            actual_bgp_cnt,
            model_parsed is not None
            and isinstance(actual_bgp_cnt, int)
            and not isinstance(actual_bgp_cnt, bool)
            and actual_bgp_cnt == gt["bgp_peer_count"],
        )

        # 6. Per-peer BGP fields
        model_peer_map, peers_is_list = _extract_peer_map(md.get("bgp_peers") if md else None)
        gt_peer_ips = set()
        for gt_peer in gt["bgp_peers"]:
            pip = gt_peer["peer_ip"]
            gt_peer_ips.add(pip)
            mp = model_peer_map.get(pip)

            actual_as = mp.get("remote_as", "<missing>") if mp else invalid_marker
            add_check(
                f"{name}.bgp_peer[{pip}].remote_as",
                gt_peer["remote_as"],
                actual_as,
                model_parsed is not None
                and mp is not None
                and isinstance(actual_as, int)
                and not isinstance(actual_as, bool)
                and actual_as == gt_peer["remote_as"],
            )

            actual_state = mp.get("state", "<missing>") if mp else invalid_marker
            add_check(
                f"{name}.bgp_peer[{pip}].state",
                gt_peer["state"],
                actual_state,
                model_parsed is not None
                and mp is not None
                and _norm_str(actual_state) == _norm_str(gt_peer["state"]),
            )

            actual_pfx = mp.get("received_prefixes", "<missing>") if mp else invalid_marker
            add_check(
                f"{name}.bgp_peer[{pip}].received_prefixes",
                gt_peer["received_prefixes"],
                actual_pfx,
                model_parsed is not None
                and mp is not None
                and isinstance(actual_pfx, int)
                and not isinstance(actual_pfx, bool)
                and actual_pfx == gt_peer["received_prefixes"],
            )

        # Flag any unexpected/hallucinated BGP peers if model emitted extra peer IPs
        if model_parsed is not None and peers_is_list:
            extra_peers = sorted(set(model_peer_map.keys()) - gt_peer_ips)
            if extra_peers:
                add_check(
                    f"{name}.bgp_unexpected_peers",
                    [],
                    extra_peers,
                    False,
                    note="Model reported BGP peer(s) not present in live output",
                )

        # 7. expected_routes_present
        actual_exp_routes = md.get("expected_routes_present", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.expected_routes_present",
            gt["expected_routes_present"],
            actual_exp_routes,
            model_parsed is not None
            and isinstance(actual_exp_routes, bool)
            and actual_exp_routes == gt["expected_routes_present"],
        )

        # 8. active_route_count
        actual_route_cnt = md.get("active_route_count", invalid_marker) if md else invalid_marker
        add_check(
            f"{name}.active_route_count",
            gt["active_route_count"],
            actual_route_cnt,
            model_parsed is not None
            and isinstance(actual_route_cnt, int)
            and not isinstance(actual_route_cnt, bool)
            and actual_route_cnt == gt["active_route_count"],
        )

        # 9. device problems
        actual_dev_probs = md.get("problems", invalid_marker) if md else invalid_marker
        gt_has_probs = len(gt["problems"]) > 0
        if model_parsed is not None and isinstance(actual_dev_probs, list):
            md_has_probs = len(actual_dev_probs) > 0
            prob_pass = (gt_has_probs == md_has_probs)
            note = ""
            if not gt_has_probs and md_has_probs:
                note = "Model flagged problem(s) on a healthy device"
            elif gt_has_probs and not md_has_probs:
                note = "Model missed real device problem(s)"
        else:
            prob_pass = False
            note = "Missing or non-list problems field"
        add_check(
            f"{name}.problems",
            gt["problems"],
            actual_dev_probs,
            prob_pass,
            note=note,
        )

    # Top-level overall_healthy
    invalid_top = "<INVALID_JSON>" if model_parsed is None else "<missing>"
    actual_overall = (
        model_parsed.get("overall_healthy", "<missing>")
        if isinstance(model_parsed, dict)
        else invalid_top
    )
    add_check(
        "overall_healthy",
        ground_truth["overall_healthy"],
        actual_overall,
        model_parsed is not None
        and isinstance(actual_overall, bool)
        and actual_overall == ground_truth["overall_healthy"],
    )

    # Top-level problems
    actual_top_probs = (
        model_parsed.get("problems", "<missing>")
        if isinstance(model_parsed, dict)
        else invalid_top
    )
    gt_top_has_probs = len(ground_truth["problems"]) > 0
    if model_parsed is not None and isinstance(actual_top_probs, list):
        md_top_has_probs = len(actual_top_probs) > 0
        top_prob_pass = (gt_top_has_probs == md_top_has_probs)
        top_note = ""
        if not gt_top_has_probs and md_top_has_probs:
            top_note = "Model reported top-level problem(s) when network is healthy"
        elif gt_top_has_probs and not md_top_has_probs:
            top_note = "Model missed top-level problem(s)"
    else:
        top_prob_pass = False
        top_note = "Missing or non-list top-level problems field"
    add_check(
        "overall.problems",
        ground_truth["problems"],
        actual_top_probs,
        top_prob_pass,
        note=top_note,
    )

    passed = sum(1 for c in checks if c["pass"])
    total = len(checks)
    mismatches = [c for c in checks if not c["pass"]]
    accuracy_pct = round((100.0 * passed / total), 1) if total else 0.0

    return {
        "json_valid": model_parsed is not None,
        "parse_error": parse_error,
        "passed": passed,
        "total": total,
        "accuracy_pct": accuracy_pct,
        "mismatches": mismatches,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
# 5. Formatting & CLI entrypoint
# ---------------------------------------------------------------------------

def _fmt_val(val: Any, max_len: int = 34) -> str:
    s = json.dumps(val) if isinstance(val, (list, dict, bool)) or val is None else str(val)
    if len(s) > max_len:
        return s[: max_len - 3] + "..."
    return s


def _extract_metrics(resp: dict[str, Any]) -> dict[str, Any]:
    timings = resp.get("timings") or {}
    usage = resp.get("usage") or {}
    prompt_tokens = timings.get("prompt_n") or usage.get("prompt_tokens")
    completion_tokens = timings.get("predicted_n") or usage.get("completion_tokens")
    prompt_tok_s = timings.get("prompt_per_second")
    gen_tok_s = timings.get("predicted_per_second")
    if prompt_tok_s is not None:
        prompt_tok_s = round(float(prompt_tok_s), 2)
    if gen_tok_s is not None:
        gen_tok_s = round(float(gen_tok_s), 2)
    return {
        "elapsed_s": resp.get("elapsed_s"),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "prompt_tok_s": prompt_tok_s,
        "gen_tok_s": gen_tok_s,
    }


def print_ground_truth_summary(gt: dict[str, Any], pal: Palette) -> None:
    print(pal.blue("Deterministic Ground Truth (live read-only show outputs):"))
    for name in DEVICE_ORDER:
        d = gt["devices"][name]
        bgp_desc = (
            ", ".join(
                f"{p['peer_ip']}(AS{p['remote_as']} {p['state']} pfx={p['received_prefixes']})"
                for p in d["bgp_peers"]
            )
            or "none"
        )
        ospf_desc = (
            f"{d['ospf_status']} ({d['ospf_neighbor_count']} nbrs, full={d['ospf_full_neighbors']})"
        )
        print(
            f"  {pal.bold(f'{name:<9}')} OSPF={ospf_desc} | "
            f"BGP={d['bgp_status']} ({bgp_desc}) | "
            f"routes(>* )={d['active_route_count']} expected_ok={d['expected_routes_present']}"
        )
    overall_str = pal.green("HEALTHY") if gt["overall_healthy"] else pal.red("DEGRADED")
    print(f"  Overall deterministic verdict: {overall_str} (problems={len(gt['problems'])})")


def print_scorecard(
    scorecard: dict[str, Any],
    metrics: dict[str, Any],
    model_name: str,
    pal: Palette,
) -> None:
    print()
    print(pal.blue(f"Model vs Deterministic Parser Scorecard (model: {model_name}):"))
    header = f"  {'FIELD':<48} {'EXPECTED':<18} {'MODEL':<22} RESULT"
    print(pal.bold(header))
    print("  " + "-" * 98)

    for c in scorecard["checks"]:
        res = pal.green("PASS") if c["pass"] else pal.red("MISMATCH")
        exp_s = _fmt_val(c["expected"], 17)
        act_s = _fmt_val(c["actual"], 21)
        print(f"  {c['field']:<48} {exp_s:<18} {act_s:<22} {res}")

    print("  " + "-" * 98)
    score_line = f"{scorecard['passed']}/{scorecard['total']} ({scorecard['accuracy_pct']}%)"
    score_colored = pal.green(score_line) if scorecard["passed"] == scorecard["total"] else pal.red(score_line)
    print(f"  Score      : {score_colored} | valid_json={scorecard['json_valid']}")
    print(
        f"  LLM timing : elapsed={metrics['elapsed_s']}s | "
        f"prompt={metrics['prompt_tokens']} tok ({metrics['prompt_tok_s']} tok/s) | "
        f"gen={metrics['completion_tokens']} tok ({metrics['gen_tok_s']} tok/s)"
    )

    if scorecard["mismatches"]:
        print()
        print(pal.red(f"Mismatches ({len(scorecard['mismatches'])}):"))
        for m in scorecard["mismatches"]:
            note = f" -- {m['note']}" if m.get("note") else ""
            print(
                f"  - {m['field']}: expected={json.dumps(m['expected'])}, "
                f"model={json.dumps(m['actual'])}{note}"
            )


def _strip_internal_gt(gt: dict[str, Any]) -> dict[str, Any]:
    clean_devices: dict[str, Any] = {}
    for name, d in gt["devices"].items():
        clean_devices[name] = {k: v for k, v in d.items() if not k.startswith("_")}
        clean_devices[name]["active_routes"] = d.get("_active_routes", [])
    return {
        "devices": clean_devices,
        "overall_healthy": gt["overall_healthy"],
        "problems": gt["problems"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Collect live router state, ask Qwen4-35B-A3B for a JSON health verdict, and judge it deterministically."
    )
    parser.add_argument(
        "--ci-ip-file",
        type=Path,
        default=Path.home() / "rf-lab" / "ci_ip.txt",
        help="Path to read-only file containing CI jump host address.",
    )
    parser.add_argument(
        "--ssh-key",
        type=Path,
        default=Path.home() / ".ssh" / "id_ed25519",
        help="SSH private key used to connect to the CI jump host.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path.home() / "qc-lab" / "results" / "netops_latest.json",
        help="Path to write redacted JSON run artifact.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.2,
        help="Sampling temperature sent to llama-server (default: 0.2).",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=1200,
        help="Maximum completion tokens (default: 1200).",
    )
    parser.add_argument(
        "--collect-only",
        action="store_true",
        help="Only collect live outputs and print deterministic ground truth (no LLM call).",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color sequences.",
    )
    args = parser.parse_args(argv)
    pal = Palette(enabled=not args.no_color)

    print(pal.blue("=== NetOps Live Verification: Qwen4-35B-A3B vs Deterministic Parser ==="))
    print("Collecting live read-only show outputs from vyos-r1, frr-core, vyos-r2 via ci...")
    raw_by_device, collect_elapsed_s = collect_all_devices(args.ci_ip_file, args.ssh_key)
    print(f"Collected 3 routers (OSPF, BGP, routes) in {collect_elapsed_s}s.\n")

    gt = build_ground_truth(raw_by_device)
    print_ground_truth_summary(gt, pal)

    if args.collect_only:
        return 0

    client = LLMClient(timeout=180, max_retries=3)
    user_prompt = build_user_prompt(raw_by_device)
    print(f"\nQuerying private LLM ({client.model}, enable_thinking=false, temp={args.temperature})...")

    resp = client.chat(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=args.max_tokens,
        temperature=args.temperature,
        enable_thinking=False,
        stream=False,
    )

    metrics = _extract_metrics(resp)
    model_raw = redact(resp.get("content", ""))
    model_parsed, had_fences, parse_err = parse_model_json(model_raw)
    scorecard = score_model_verdict(gt, model_parsed, parse_err)

    print_scorecard(scorecard, metrics, resp.get("model", client.model), pal)

    # Save redacted JSON artifact
    artifact = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": resp.get("model", client.model),
        "temperature": args.temperature,
        "enable_thinking": False,
        "collect_elapsed_s": collect_elapsed_s,
        "llm_metrics": metrics,
        "had_markdown_fences": had_fences,
        "ground_truth": _strip_internal_gt(gt),
        "model_raw_content": model_raw,
        "model_parsed": model_parsed,
        "scorecard": scorecard,
        "raw_outputs": {
            dev: {k: redact(v) for k, v in sections.items()}
            for dev, sections in raw_by_device.items()
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        redact(json.dumps(artifact, indent=2)) + "\n",
        encoding="utf-8",
    )
    print(f"\nSaved redacted run artifact: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
