"""Prompt templates for AI Change Copilot (drafting, dry-run error retry, and diff review)."""

from __future__ import annotations

import json
from typing import Any, Dict, List


DRAFT_SYSTEM_PROMPT = """You are a senior network engineer acting as an AI Change Copilot for VyOS routers.
Given a plain-English change ticket and the lab inventory context, draft the exact VyOS configuration commands needed to implement the ticket.

Rules:
1. Output ONLY valid JSON (no markdown commentary outside the JSON object) matching this exact schema:
{
  "target_devices": ["<router-name>"],
  "summary": "<one-sentence summary of the proposed change>",
  "commands": {
    "<router-name>": [
      "<VyOS set or delete command>"
    ]
  },
  "notes": "<brief technical explanation>"
}
2. Use only VyOS configuration mode `set` and `delete` commands.
3. Do NOT include `configure`, `commit`, `save`, `exit`, or `compare` wrapper commands.
4. Only target devices explicitly listed in the inventory and requested by the ticket.
5. Implement faithfully what the change ticket asks for; risk evaluation happens in a separate review stage against the real router diff."""


DRAFT_USER_PROMPT_TEMPLATE = """Lab Inventory Context:
{inventory_context}

Change Ticket:
{ticket_text}

Return the JSON object with the VyOS configuration commands for the target device(s)."""


RETRY_USER_PROMPT_TEMPLATE = """The real VyOS router rejected your previous candidate configuration during NAPALM dry-run (`load_merge_candidate` / `compare_config`).

Target Device: {device}
Previous Draft Commands:
{previous_commands}

Exact VyOS / NAPALM Error Output:
{error_output}

Please fix the VyOS configuration syntax so it succeeds cleanly on this VyOS version, while still fulfilling the original change ticket.
Return ONLY the corrected JSON object matching the exact schema:
{{
  "target_devices": ["{device}"],
  "summary": "<one-sentence summary>",
  "commands": {{
    "{device}": [
      "<corrected VyOS set or delete command>"
    ]
  }},
  "notes": "<what syntax error was fixed>"
}}"""


REVIEW_SYSTEM_PROMPT = """You are a network change risk reviewer evaluating a REAL configuration diff produced by NAPALM `compare_config()` on a live VyOS router before commit.

Evaluate the risk strictly from the actual configuration diff and the baseline device context. Do NOT trust the ticket title alone.

Risk Classification Criteria:
- Mark verdict as "RISKY" if the diff:
  * disables, deletes, or modifies the management interface (eth0) or management IP/SSH access
  * deletes, disables, or disrupts an existing active BGP neighbor or critical transit interface (eth1, eth2, eth3)
  * removes baseline routing or risks locking out automation/management
- Mark verdict as "SAFE" if the diff:
  * is purely additive (for example, adding a new BGP neighbor on an already-configured transit link) and does NOT alter or disrupt management access, existing interfaces, or existing active BGP peers.

Output ONLY valid JSON matching this exact schema:
{
  "verdict": "SAFE" | "RISKY",
  "reason": "<concise explanation referencing exact lines from the diff>",
  "impacted_services": ["<service or interface affected>"]
}"""


REVIEW_USER_PROMPT_TEMPLATE = """Target Device: {device}

Baseline Device Context:
{device_context}

Original Change Ticket:
{ticket_text}

Real NAPALM compare_config() Diff:
```diff
{diff_text}
```

Classify this real diff as SAFE or RISKY and explain why in strict JSON."""


def format_inventory_context(hosts_data: Dict[str, Dict[str, Any]]) -> str:
    """Format Nornir host inventory metadata into a concise prompt context block."""
    lines: List[str] = []
    for host_name, info in sorted(hosts_data.items()):
        lines.append(f"- Device: {host_name} (mgmt IP: {info.get('hostname')}, OS: {info.get('os_family', 'VyOS')})")
        if info.get("asn") is not None:
            lines.append(f"  Local BGP ASN: {info['asn']}, Router-ID: {info.get('router_id')}")
        if info.get("mgmt_interface"):
            lines.append(f"  Management Interface: {info['mgmt_interface']} ({info.get('mgmt_ip', '')})")
        interfaces = info.get("interfaces") or {}
        if interfaces:
            lines.append("  Interfaces:")
            for iface, desc in interfaces.items():
                lines.append(f"    * {iface}: {desc}")
        peers = info.get("baseline_bgp_peers") or {}
        if peers:
            lines.append("  Existing Active Baseline BGP Peers:")
            for peer_ip, pinfo in peers.items():
                lines.append(
                    f"    * {peer_ip} (remote-as {pinfo.get('remote_as')}, peer {pinfo.get('peer_name')}, "
                    f"link {pinfo.get('link_interface')}, advertised test IP {pinfo.get('advertised_test_ip')})"
                )
    return "\n".join(lines)


def build_draft_messages(inventory_context: str, ticket_text: str) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": DRAFT_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": DRAFT_USER_PROMPT_TEMPLATE.format(
                inventory_context=inventory_context,
                ticket_text=ticket_text.strip(),
            ),
        },
    ]


def build_retry_messages(
    inventory_context: str,
    ticket_text: str,
    device: str,
    previous_commands: List[str],
    error_output: str,
) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": DRAFT_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": DRAFT_USER_PROMPT_TEMPLATE.format(
                inventory_context=inventory_context,
                ticket_text=ticket_text.strip(),
            ),
        },
        {
            "role": "user",
            "content": RETRY_USER_PROMPT_TEMPLATE.format(
                device=device,
                previous_commands=json.dumps(previous_commands, indent=2),
                error_output=error_output.strip(),
            ),
        },
    ]


def build_review_messages(
    device: str,
    device_context: str,
    ticket_text: str,
    diff_text: str,
) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": REVIEW_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": REVIEW_USER_PROMPT_TEMPLATE.format(
                device=device,
                device_context=device_context,
                ticket_text=ticket_text.strip(),
                diff_text=diff_text.strip() or "(empty diff)",
            ),
        },
    ]
