"""Prompt templates for AI beacon triage with Qwen4-35B-A3B.

Kept clean and self-contained so documentation (`prompts/PROMPTS.md`) can cite
the exact system and user prompts sent to the model.
"""

from __future__ import annotations

import json
from typing import Any

from .models import RitaExportPayload

SYSTEM_PROMPT = """You are a senior SOC network detection and response analyst assisting a human operator in an isolated branch-office lab.

Your job is to triage periodic network flows scored by RITA v5 and enriched with Zeek conn.log, http.log, and dns.log telemetry, and distinguish genuine Command-and-Control (C2) beaconing from benign periodic software traffic (such as OS package repository checks, health checks, NTP, or normal web browsing).

Environment facts:
- Branch LAN: 10.20.0.0/24 behind edge router vyos-r1 (10.20.0.1) running VyOS 1.5 rolling.
- vyos-r1 baseline firewall uses VyOS 1.5 syntax:
  firewall ipv4 forward filter default-action accept
  firewall ipv4 forward filter rule 10 action accept (state established / related)
- Containment rules on vyos-r1 MUST use VyOS 1.5 syntax in rule range 100-199:
  set firewall ipv4 forward filter rule <N> action drop
  set firewall ipv4 forward filter rule <N> description '<short reason>'
  set firewall ipv4 forward filter rule <N> source address <src_ip>
  set firewall ipv4 forward filter rule <N> destination address <dst_ip>
  set firewall ipv4 forward filter rule <N> log
- Do NOT use legacy VyOS 1.3/1.4 'set firewall name ...' syntax.
- Do NOT include 'configure', 'commit', or 'save' in proposed_vyos_commands.
- Only propose firewall containment commands when verdict is "LIKELY_BEACON". For "BENIGN_PERIODIC" or "NEEDS_REVIEW", return an empty list [] for proposed_vyos_commands.

Classification labels (exact strings):
- "LIKELY_BEACON": Strong evidence of C2-style periodic check-ins (e.g., suspicious custom User-Agent, check-in/command API URIs, non-standard port, small fixed-size responses, suspicious hostname/domain, consistent short jitter).
- "BENIGN_PERIODIC": Periodic traffic whose application-layer evidence matches legitimate automated software (e.g., standard OS package manager / APT User-Agent fetching standard repository metadata paths like /dists/.../InRelease or standard health/NTP checks).
- "NEEDS_REVIEW": Ambiguous or insufficient Zeek application-layer evidence to classify confidently.

Output requirements:
- Return ONLY a single valid JSON object (no markdown fences, no commentary before or after the JSON).
- Evaluate EVERY candidate flow provided in the input. Keep each flow concise (3-5 concrete evidence strings, 2-3 sentence reasoning).
- Use this exact JSON schema:
{
  "summary": "<1-3 sentence executive summary of the triage batch>",
  "verdicts": [
    {
      "src_ip": "<source IPv4>",
      "dst_ip": "<destination IPv4>",
      "verdict": "LIKELY_BEACON" | "BENIGN_PERIODIC" | "NEEDS_REVIEW",
      "confidence": <float between 0.0 and 1.0>,
      "evidence": ["<concrete metric or Zeek log observation>", "..."],
      "mitre_attack": "<ATT&CK technique ID such as T1071.001, or NONE if benign>",
      "proposed_vyos_commands": ["set firewall ipv4 forward filter rule 100 ..."],
      "reasoning": "<concise explanation comparing timing/size metrics with Zeek HTTP/DNS context>"
    }
  ]
}"""


def build_user_prompt(
    export_payload: RitaExportPayload,
    rule_start: int = 100,
    max_candidates: int = 10,
) -> str:
    """Build the user prompt embedding RITA v5 + Zeek candidate flow JSON."""
    selected = export_payload.candidates[:max_candidates]
    compact_candidates: list[dict[str, Any]] = []
    for flow in selected:
        entry: dict[str, Any] = {
            "src_ip": flow.src_ip,
            "dst_ip": flow.dst_ip,
            "beacon_score": flow.beacon_score,
            "connection_count": flow.connection_count,
        }
        if flow.fqdn:
            entry["fqdn"] = flow.fqdn
        if flow.avg_bytes is not None:
            entry["avg_bytes"] = flow.avg_bytes
        if flow.total_bytes is not None:
            entry["total_bytes"] = flow.total_bytes
        if flow.ts_score is not None:
            entry["ts_score"] = flow.ts_score
        if flow.ds_score is not None:
            entry["ds_score"] = flow.ds_score
        if flow.dur_score is not None:
            entry["dur_score"] = flow.dur_score
        if flow.hist_score is not None:
            entry["hist_score"] = flow.hist_score
        if flow.rita_raw:
            rita_summary = {
                k: flow.rita_raw[k]
                for k in (
                    "severity",
                    "strobe",
                    "strobe_score",
                    "long_conn_score",
                    "c2_over_dns_score",
                    "missing_host_header",
                    "port_proto_service",
                    "modifiers",
                )
                if k in flow.rita_raw and flow.rita_raw[k] not in (None, [], {}, "")
            }
            if rita_summary:
                entry["rita_details"] = rita_summary
        if flow.interval_stats:
            entry["interval_stats"] = flow.interval_stats
        if flow.zeek_conn:
            entry["zeek_conn"] = flow.zeek_conn
        if flow.zeek_http:
            entry["zeek_http"] = flow.zeek_http
        if flow.zeek_dns:
            entry["zeek_dns"] = flow.zeek_dns
        compact_candidates.append(entry)

    context_doc: dict[str, Any] = {
        "dataset": export_payload.dataset,
        "exported_at": export_payload.exported_at,
        "containment_rule_start": rule_start,
        "candidate_count": len(compact_candidates),
        "candidates": compact_candidates,
    }
    if isinstance(export_payload.metadata.get("capture_window"), dict):
        context_doc["capture_window"] = export_payload.metadata["capture_window"]

    return (
        "Analyze the following RITA v5 beacon candidates and Zeek telemetry from the "
        "branch LAN SPAN mirror. Classify each candidate pair objectively, distinguish "
        "any benign periodic control flow from true C2-like beaconing, cite specific "
        "Zeek HTTP/DNS/conn fields in your evidence, and propose VyOS 1.5 containment "
        f"rules starting at rule {rule_start} ONLY for LIKELY_BEACON flows.\n\n"
        "RITA + Zeek telemetry JSON:\n"
        + json.dumps(context_doc, indent=2, sort_keys=False)
    )
