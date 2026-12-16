"""Data models, RITA+Zeek export normalization, LLM JSON parsing, and VyOS 1.5 validation.

This module intentionally preserves raw LLM output and records every syntax,
scope, or logic mistake caught during validation so human operators and reports
can evaluate the model honestly.
"""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

VerdictType = Literal["LIKELY_BEACON", "BENIGN_PERIODIC", "NEEDS_REVIEW"]
IssueSeverity = Literal["error", "warning", "info"]

# Allowed lab-only IPv4 networks (RFC 1918 + RFC 5737 documentation ranges)
LAB_ALLOWED_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)

# VyOS 1.5 regex for valid forward filter rule set commands
_VYOS15_RULE_RE = re.compile(
    r"^set\s+firewall\s+ipv4\s+forward\s+filter\s+rule\s+(\d+)\s+(.+)$"
)
_LEGACY_VYOS_PATTERNS = (
    re.compile(r"\bfirewall\s+name\b", re.IGNORECASE),
    re.compile(r"\binterfaces\s+ethernet\b.*\bfirewall\s+(?:in|out|local)\b", re.IGNORECASE),
    re.compile(r"\bfirewall\s+ipv4\s+name\b", re.IGNORECASE),
)
_FORBIDDEN_CMD_RE = re.compile(
    r"^\s*(?:delete|reboot|poweroff|reset|set\s+system|set\s+interfaces|set\s+protocols|set\s+service)",
    re.IGNORECASE,
)
_WRAPPER_CMD_RE = re.compile(
    r"^\s*(?:configure|commit|save|exit|end|run\s+.*)$", re.IGNORECASE
)


def is_lab_ipv4(ip_str: str) -> bool:
    """Return True if ip_str is a valid single IPv4 host inside RFC 1918 or RFC 5737."""
    try:
        addr = ipaddress.ip_address(ip_str.split("/")[0].strip())
    except ValueError:
        return False
    if not isinstance(addr, ipaddress.IPv4Address):
        return False
    return any(addr in net for net in LAB_ALLOWED_NETWORKS)


class CandidateFlow(BaseModel):
    """Normalized RITA + Zeek candidate flow sent to the LLM for triage."""

    src_ip: str
    dst_ip: str
    fqdn: str | None = None
    beacon_score: float = 0.0
    connection_count: int = 0
    avg_bytes: float | None = None
    total_bytes: int | None = None
    ts_score: float | None = None
    ds_score: float | None = None
    dur_score: float | None = None
    hist_score: float | None = None
    interval_stats: dict[str, Any] = Field(default_factory=dict)
    rita_raw: dict[str, Any] = Field(default_factory=dict)
    zeek_conn: dict[str, Any] = Field(default_factory=dict)
    zeek_http: dict[str, Any] = Field(default_factory=dict)
    zeek_dns: dict[str, Any] = Field(default_factory=dict)


class RitaExportPayload(BaseModel):
    """Normalized container for sensor/rita_export.py JSON output."""

    dataset: str = "branch_lab"
    exported_at: str | None = None
    zeek_log_dir: str | None = None
    candidates: list[CandidateFlow] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


def _pick(mapping: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def normalize_rita_export(raw_data: Any) -> RitaExportPayload:
    """Adapt sensor/rita_export.py output (dict or list) into RitaExportPayload."""
    if isinstance(raw_data, list):
        raw_items = raw_data
        top: dict[str, Any] = {}
    elif isinstance(raw_data, dict):
        top = raw_data
        raw_items = (
            _pick(
                raw_data,
                "candidates",
                "beacons",
                "flows",
                "results",
                "pairs",
                default=[],
            )
            or []
        )
    else:
        raise ValueError(f"Unsupported RITA export JSON root type: {type(raw_data).__name__}")

    candidates: list[CandidateFlow] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        src_ip = str(_pick(item, "src_ip", "src", "source_ip", "id.orig_h", default="")).strip()
        dst_ip = str(_pick(item, "dst_ip", "dst", "dest_ip", "dst_host", "id.resp_h", default="")).strip()
        if not src_ip or not dst_ip:
            continue

        score_val = _pick(
            item,
            "beacon_score",
            "score",
            "final_score",
            "rita_score",
            default=0.0,
        )
        try:
            score_f = float(score_val)
        except (TypeError, ValueError):
            score_f = 0.0

        conn_count_val = _pick(
            item,
            "connection_count",
            "connections",
            "conn_count",
            "count",
            default=0,
        )
        try:
            conn_count = int(conn_count_val)
        except (TypeError, ValueError):
            conn_count = 0

        # Nested or top-level Zeek context
        zeek_block = item.get("zeek") if isinstance(item.get("zeek"), dict) else {}
        zeek_conn = (
            item.get("zeek_conn")
            or item.get("conn")
            or zeek_block.get("conn")
            or {}
        )
        zeek_http = (
            item.get("zeek_http")
            or item.get("http")
            or zeek_block.get("http")
            or {}
        )
        zeek_dns = (
            item.get("zeek_dns")
            or item.get("dns")
            or zeek_block.get("dns")
            or {}
        )
        interval_stats = (
            item.get("interval_stats")
            or item.get("intervals")
            or item.get("timing")
            or {}
        )
        rita_raw = (
            item.get("rita")
            if isinstance(item.get("rita"), dict)
            else {
                k: v
                for k, v in item.items()
                if k not in {"zeek", "zeek_conn", "zeek_http", "zeek_dns", "conn", "http", "dns"}
            }
        )

        candidates.append(
            CandidateFlow(
                src_ip=src_ip,
                dst_ip=dst_ip,
                fqdn=_pick(item, "fqdn", "hostname"),
                beacon_score=score_f,
                connection_count=conn_count,
                avg_bytes=_pick(item, "avg_bytes", "mean_bytes"),
                total_bytes=_pick(item, "total_bytes", "bytes"),
                ts_score=_pick(item, "ts_score", "ts"),
                ds_score=_pick(item, "ds_score", "ds"),
                dur_score=_pick(item, "dur_score", "dur"),
                hist_score=_pick(item, "hist_score", "hist"),
                interval_stats=interval_stats if isinstance(interval_stats, dict) else {"raw": interval_stats},
                rita_raw=rita_raw,
                zeek_conn=zeek_conn if isinstance(zeek_conn, dict) else {"raw": zeek_conn},
                zeek_http=zeek_http if isinstance(zeek_http, dict) else {"raw": zeek_http},
                zeek_dns=zeek_dns if isinstance(zeek_dns, dict) else {"raw": zeek_dns},
            )
        )

    metadata = {
        k: v
        for k, v in top.items()
        if k not in {"candidates", "beacons", "flows", "results", "pairs"}
    }
    return RitaExportPayload(
        dataset=str(_pick(top, "dataset", "db", default="branch_lab")),
        exported_at=_pick(top, "exported_at", "generated_at_utc", "timestamp", "generated_at"),
        zeek_log_dir=_pick(top, "zeek_log_dir", "log_dir"),
        candidates=candidates,
        metadata=metadata,
    )


class LLMVerdict(BaseModel):
    """Per-flow verdict returned by the local LLM."""

    src_ip: str
    dst_ip: str
    verdict: VerdictType
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list)
    mitre_attack: str = "NONE"
    proposed_vyos_commands: list[str] = Field(default_factory=list)
    reasoning: str = ""

    @field_validator("verdict", mode="before")
    @classmethod
    def _normalize_verdict(cls, v: Any) -> str:
        if isinstance(v, str):
            return v.strip().upper().replace(" ", "_")
        return v

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp_confidence(cls, v: Any) -> float:
        val = float(v)
        if val > 1.0 and val <= 100.0:
            # Handle percentage if model returns e.g. 92 instead of 0.92
            val = round(val / 100.0, 4)
        return max(0.0, min(1.0, val))

    @field_validator("mitre_attack", mode="before")
    @classmethod
    def _normalize_mitre(cls, v: Any) -> str:
        if v is None or str(v).strip() == "":
            return "NONE"
        return str(v).strip()

    @field_validator("proposed_vyos_commands", mode="before")
    @classmethod
    def _normalize_cmds(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            return [line.strip() for line in v.splitlines() if line.strip()]
        if isinstance(v, list):
            return [str(line).strip() for line in v if str(line).strip()]
        return []


class LLMResponseEnvelope(BaseModel):
    """Parsed top-level JSON structure returned by the LLM."""

    summary: str = ""
    verdicts: list[LLMVerdict] = Field(default_factory=list)


class CommandValidationIssue(BaseModel):
    """A concrete mistake or warning detected in the LLM's proposed VyOS commands."""

    severity: IssueSeverity
    code: str
    message: str
    command: str = ""


class VyOSValidationReport(BaseModel):
    """Transparent audit of the LLM's proposed VyOS 1.5 containment commands."""

    src_ip: str
    dst_ip: str
    verdict: VerdictType
    raw_commands: list[str] = Field(default_factory=list)
    cleaned_commands: list[str] = Field(default_factory=list)
    normalized_commands: list[str] = Field(default_factory=list)
    rule_num: int | None = None
    valid_as_is: bool = False
    issues: list[CommandValidationIssue] = Field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "warning")


def extract_json_from_llm_text(raw_text: str) -> tuple[Any, list[str]]:
    """Parse JSON from raw LLM output, recording any formatting deviations honestly."""
    notes: list[str] = []
    text = raw_text.strip()

    # Strip <think>...</think> blocks if the model emitted any despite enable_thinking=false
    if "<think>" in text:
        notes.append("Model emitted <think> block despite enable_thinking=false; stripped before JSON parse.")
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    # Strip markdown fences if present
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        notes.append("Model wrapped JSON in markdown code fences despite strict-JSON instruction.")
        text = fence_match.group(1).strip()

    try:
        return json.loads(text), notes
    except json.JSONDecodeError:
        # Attempt recovery by locating outermost JSON object or array
        start_obj = text.find("{")
        end_obj = text.rfind("}")
        start_arr = text.find("[")
        end_arr = text.rfind("]")

        candidates: list[str] = []
        if start_obj != -1 and end_obj > start_obj:
            candidates.append(text[start_obj : end_obj + 1])
        if start_arr != -1 and end_arr > start_arr:
            candidates.append(text[start_arr : end_arr + 1])

        for cand in candidates:
            try:
                parsed = json.loads(cand)
                notes.append("Model included surrounding prose outside JSON; extracted outermost JSON block.")
                return parsed, notes
            except json.JSONDecodeError:
                continue
        raise ValueError("Could not parse valid JSON from LLM response.")


def parse_llm_verdicts(raw_text: str) -> tuple[LLMResponseEnvelope, list[str]]:
    """Parse and validate LLM JSON output into LLMResponseEnvelope + parse notes."""
    parsed, notes = extract_json_from_llm_text(raw_text)

    if isinstance(parsed, list):
        notes.append("Model returned a top-level JSON array instead of an object with 'verdicts'.")
        envelope = LLMResponseEnvelope(summary="", verdicts=[LLMVerdict.model_validate(v) for v in parsed])
        return envelope, notes

    if isinstance(parsed, dict):
        # Accept either {"verdicts": [...]} or a single verdict object
        if "verdicts" in parsed and isinstance(parsed["verdicts"], list):
            # Track if confidence was given as 0-100 scale before validation clamps it
            for item in parsed["verdicts"]:
                if isinstance(item, dict) and isinstance(item.get("confidence"), (int, float)):
                    if item["confidence"] > 1.0:
                        notes.append(
                            f"Model returned confidence={item['confidence']} (>1.0) for "
                            f"{item.get('src_ip')}->{item.get('dst_ip')}; normalized to 0..1."
                        )
            envelope = LLMResponseEnvelope.model_validate(parsed)
            return envelope, notes
        if "verdict" in parsed and "src_ip" in parsed:
            notes.append("Model returned a single verdict object instead of a 'verdicts' array.")
            envelope = LLMResponseEnvelope(
                summary=str(parsed.get("summary", "")),
                verdicts=[LLMVerdict.model_validate(parsed)],
            )
            return envelope, notes

    raise ValueError("Parsed LLM JSON does not contain a 'verdicts' list or verdict object.")


def build_canonical_vyos15_commands(
    rule_num: int,
    src_ip: str,
    dst_ip: str,
    description: str | None = None,
    log: bool = True,
) -> list[str]:
    """Build safe, canonical VyOS 1.5 firewall ipv4 forward filter drop commands."""
    desc = (description or f"AI-triage block beacon {src_ip} to {dst_ip}").replace("'", "")
    if len(desc) > 80:
        desc = desc[:80]
    cmds = [
        f"set firewall ipv4 forward filter rule {rule_num} action drop",
        f"set firewall ipv4 forward filter rule {rule_num} description '{desc}'",
        f"set firewall ipv4 forward filter rule {rule_num} source address {src_ip}",
        f"set firewall ipv4 forward filter rule {rule_num} destination address {dst_ip}",
    ]
    if log:
        cmds.append(f"set firewall ipv4 forward filter rule {rule_num} log")
    return cmds


def _extract_ip_and_prefix(val: str) -> tuple[str | None, int | None]:
    token = val.strip().strip("'\"")
    if "/" in token:
        try:
            net = ipaddress.ip_network(token, strict=False)
            if isinstance(net, ipaddress.IPv4Network):
                return str(net.network_address), net.prefixlen
        except ValueError:
            return None, None
    try:
        addr = ipaddress.ip_address(token)
        if isinstance(addr, ipaddress.IPv4Address):
            return str(addr), 32
    except ValueError:
        return None, None
    return None, None


def validate_vyos_commands(
    verdict: LLMVerdict,
    default_rule_num: int = 100,
    allowed_rule_min: int = 100,
    allowed_rule_max: int = 199,
) -> VyOSValidationReport:
    """Inspect LLM proposed VyOS commands for VyOS 1.5 compliance and targeting accuracy.

    Never silently hides mistakes: every issue is recorded in `report.issues`.
    """
    issues: list[CommandValidationIssue] = []
    raw_cmds = list(verdict.proposed_vyos_commands)
    cleaned_cmds: list[str] = []

    if verdict.verdict != "LIKELY_BEACON":
        if raw_cmds:
            issues.append(
                CommandValidationIssue(
                    severity="error",
                    code="UNEXPECTED_BLOCK_FOR_NON_BEACON",
                    message=(
                        f"Verdict is {verdict.verdict}, yet the LLM proposed "
                        f"{len(raw_cmds)} firewall command(s). Containment must only target LIKELY_BEACON."
                    ),
                    command=raw_cmds[0],
                )
            )
        return VyOSValidationReport(
            src_ip=verdict.src_ip,
            dst_ip=verdict.dst_ip,
            verdict=verdict.verdict,
            raw_commands=raw_cmds,
            cleaned_commands=[],
            normalized_commands=[],
            rule_num=None,
            valid_as_is=(len(issues) == 0),
            issues=issues,
        )

    # LIKELY_BEACON path
    if not is_lab_ipv4(verdict.src_ip) or not is_lab_ipv4(verdict.dst_ip):
        issues.append(
            CommandValidationIssue(
                severity="error",
                code="NON_LAB_IP",
                message=(
                    f"Flow ({verdict.src_ip} -> {verdict.dst_ip}) contains a non-RFC1918/RFC5737 "
                    "address; refusing to generate containment commands."
                ),
            )
        )
        return VyOSValidationReport(
            src_ip=verdict.src_ip,
            dst_ip=verdict.dst_ip,
            verdict=verdict.verdict,
            raw_commands=raw_cmds,
            cleaned_commands=[],
            normalized_commands=[],
            rule_num=None,
            valid_as_is=False,
            issues=issues,
        )

    normalized_cmds = build_canonical_vyos15_commands(
        rule_num=default_rule_num,
        src_ip=verdict.src_ip,
        dst_ip=verdict.dst_ip,
    )

    if not raw_cmds:
        issues.append(
            CommandValidationIssue(
                severity="error",
                code="MISSING_CONTAINMENT_COMMANDS",
                message="Verdict is LIKELY_BEACON, but proposed_vyos_commands is empty.",
            )
        )
        return VyOSValidationReport(
            src_ip=verdict.src_ip,
            dst_ip=verdict.dst_ip,
            verdict=verdict.verdict,
            raw_commands=raw_cmds,
            cleaned_commands=[],
            normalized_commands=normalized_cmds,
            rule_num=default_rule_num,
            valid_as_is=False,
            issues=issues,
        )

    seen_rules: set[int] = set()
    has_drop_action = False
    has_src_match = False
    has_dst_match = False
    has_protocol = False
    has_port = False
    has_description = False

    for cmd in raw_cmds:
        stripped = cmd.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if _WRAPPER_CMD_RE.match(stripped):
            issues.append(
                CommandValidationIssue(
                    severity="warning",
                    code="WRAPPER_CMD_INCLUDED",
                    message=(
                        f"LLM included interactive wrapper command '{stripped}'; "
                        "vyos_fw.py manages configure/commit/save automatically."
                    ),
                    command=stripped,
                )
            )
            continue

        if _FORBIDDEN_CMD_RE.match(stripped):
            issues.append(
                CommandValidationIssue(
                    severity="error",
                    code="FORBIDDEN_COMMAND",
                    message=f"Disallowed non-firewall/destructive command proposed: '{stripped}'.",
                    command=stripped,
                )
            )
            continue

        if any(pat.search(stripped) for pat in _LEGACY_VYOS_PATTERNS):
            issues.append(
                CommandValidationIssue(
                    severity="error",
                    code="LEGACY_VYOS_SYNTAX",
                    message=(
                        "LLM used legacy VyOS 1.3/1.4 'firewall name' syntax instead of "
                        "VyOS 1.5 'set firewall ipv4 forward filter rule <N> ...'."
                    ),
                    command=stripped,
                )
            )
            continue

        m = _VYOS15_RULE_RE.match(stripped)
        if not m:
            issues.append(
                CommandValidationIssue(
                    severity="error",
                    code="INVALID_VYOS15_SYNTAX",
                    message=(
                        "Command does not match VyOS 1.5 "
                        "'set firewall ipv4 forward filter rule <N> ...' syntax."
                    ),
                    command=stripped,
                )
            )
            continue

        rule_num = int(m.group(1))
        rest = m.group(2).strip()
        seen_rules.add(rule_num)

        if not (allowed_rule_min <= rule_num <= allowed_rule_max):
            issues.append(
                CommandValidationIssue(
                    severity="error",
                    code="RULE_NUM_OUT_OF_RANGE",
                    message=(
                        f"Rule {rule_num} is outside the containment range "
                        f"{allowed_rule_min}-{allowed_rule_max} (baseline uses rule 10)."
                    ),
                    command=stripped,
                )
            )

        if rest.startswith("action "):
            action = rest.split(None, 1)[1].strip().strip("'\"")
            if action in {"drop", "reject"}:
                has_drop_action = True
            else:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="WRONG_ACTION",
                        message=f"Containment rule must use action 'drop', not '{action}'.",
                        command=stripped,
                    )
                )
        elif rest.startswith("source address "):
            val = rest[len("source address ") :].strip()
            ip_val, prefix = _extract_ip_and_prefix(val)
            if ip_val is None:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="INVALID_SOURCE_IP",
                        message=f"Unparseable source address '{val}'.",
                        command=stripped,
                    )
                )
            elif prefix != 32:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="OVERBROAD_SOURCE_CIDR",
                        message=(
                            f"Source address '{val}' is a /{prefix} subnet instead of host {verdict.src_ip}."
                        ),
                        command=stripped,
                    )
                )
            elif ip_val != verdict.src_ip:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="WRONG_SOURCE_IP",
                        message=f"Source address '{ip_val}' does not match flow src_ip '{verdict.src_ip}'.",
                        command=stripped,
                    )
                )
            else:
                has_src_match = True
        elif rest.startswith("destination address "):
            val = rest[len("destination address ") :].strip()
            ip_val, prefix = _extract_ip_and_prefix(val)
            if ip_val is None:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="INVALID_DEST_IP",
                        message=f"Unparseable destination address '{val}'.",
                        command=stripped,
                    )
                )
            elif prefix != 32:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="OVERBROAD_DEST_CIDR",
                        message=(
                            f"Destination address '{val}' is a /{prefix} subnet instead of host {verdict.dst_ip}."
                        ),
                        command=stripped,
                    )
                )
            elif ip_val != verdict.dst_ip:
                issues.append(
                    CommandValidationIssue(
                        severity="error",
                        code="WRONG_DEST_IP",
                        message=(
                            f"Destination address '{ip_val}' does not match flow dst_ip '{verdict.dst_ip}'."
                        ),
                        command=stripped,
                    )
                )
            else:
                has_dst_match = True
        elif rest.startswith("protocol "):
            has_protocol = True
        elif rest.startswith("destination port ") or rest.startswith("source port "):
            has_port = True
        elif rest.startswith("description "):
            has_description = True
        elif rest == "log" or rest.startswith("log "):
            pass
        else:
            issues.append(
                CommandValidationIssue(
                    severity="warning",
                    code="UNRECOGNIZED_ATTRIBUTE",
                    message=f"Uncommon VyOS 1.5 rule attribute '{rest}'; verify manually before applying.",
                    command=stripped,
                )
            )

        cleaned_cmds.append(stripped)

    if len(seen_rules) > 1:
        issues.append(
            CommandValidationIssue(
                severity="warning",
                code="MULTIPLE_RULE_NUMBERS",
                message=f"LLM split containment across multiple rule numbers: {sorted(seen_rules)}.",
            )
        )
    if not has_drop_action:
        issues.append(
            CommandValidationIssue(
                severity="error",
                code="MISSING_DROP_ACTION",
                message="Proposed VyOS 1.5 rule is missing 'action drop'.",
            )
        )
    if not has_src_match:
        issues.append(
            CommandValidationIssue(
                severity="error",
                code="MISSING_SOURCE_ADDRESS",
                message=f"Proposed VyOS 1.5 rule does not scope 'source address {verdict.src_ip}'.",
            )
        )
    if not has_dst_match:
        issues.append(
            CommandValidationIssue(
                severity="error",
                code="MISSING_DEST_ADDRESS",
                message=f"Proposed VyOS 1.5 rule does not scope 'destination address {verdict.dst_ip}'.",
            )
        )
    if has_port and not has_protocol:
        issues.append(
            CommandValidationIssue(
                severity="error",
                code="PORT_WITHOUT_PROTOCOL",
                message=(
                    "VyOS 1.5 requires 'protocol tcp' (or udp) whenever 'destination port' "
                    "or 'source port' is specified."
                ),
            )
        )
    if not has_description:
        issues.append(
            CommandValidationIssue(
                severity="info",
                code="MISSING_DESCRIPTION",
                message="Rule has no 'description' attribute (recommended for auditability).",
            )
        )

    chosen_rule = (
        min(seen_rules)
        if seen_rules and allowed_rule_min <= min(seen_rules) <= allowed_rule_max
        else default_rule_num
    )
    normalized_cmds = build_canonical_vyos15_commands(
        rule_num=chosen_rule,
        src_ip=verdict.src_ip,
        dst_ip=verdict.dst_ip,
    )

    has_errors = any(i.severity == "error" for i in issues)
    return VyOSValidationReport(
        src_ip=verdict.src_ip,
        dst_ip=verdict.dst_ip,
        verdict=verdict.verdict,
        raw_commands=raw_cmds,
        cleaned_commands=cleaned_cmds,
        normalized_commands=normalized_cmds,
        rule_num=chosen_rule,
        valid_as_is=(not has_errors and len(cleaned_cmds) > 0),
        issues=issues,
    )
