#!/usr/bin/env python3
"""AI Beacon Triage & VyOS 1.5 Containment CLI.

Subcommands:
  analyze   Load RITA+Zeek export JSON, query local LLM (qwen4-35b-a3b),
            validate proposed VyOS 1.5 commands honestly, and optionally apply.
  apply     Display proposed VyOS 1.5 containment commands (with validation
            warnings), prompt for human approval, and commit/save on vyos-r1.
  verify    Sample fresh Zeek logs and VyOS firewall counters to prove the
            beacon is blocked while normal + benign periodic traffic succeed.
  rollback  Remove the containment rule from vyos-r1 (and optionally verify
            connectivity restores).
  show-fw   Show current vyos-r1 firewall ipv4 forward filter rules/counters.
  health    Verify LLM API endpoint reachability without exposing URL or key.

Security contract:
- Never prints, logs, or saves LLM_BASE_URL or LLM_API_KEY.
- Light-theme-friendly Rich console colors (no light yellow or white text).
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Support both `python triage/triage.py` and `python -m triage.triage`
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from triage.llm_client import (
    LLMClientError,
    OpenAICompatClient,
    SecretRedactor,
    load_llm_config,
)
from triage.models import (
    LLMVerdict,
    VyOSValidationReport,
    build_canonical_vyos15_commands,
    normalize_rita_export,
    parse_llm_verdicts,
    validate_vyos_commands,
)
from triage.prompts import SYSTEM_PROMPT, build_user_prompt
from triage.vyos_fw import VyOSFirewallError, VyOSFirewallManager

# Light-theme-friendly console (no white/light-yellow foreground text)
console = Console(highlight=False)

DEFAULT_ZEEK_LOG_DIRS = (
    Path("/var/log/zeek-lab/live"),
    Path("/var/log/zeek-lab"),
    Path("/opt/zeek/logs/current"),
)
FAILED_CONN_STATES = {"S0", "REJ", "RSTOS0", "RSTRH", "SH", "SHR", "OTH"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _verdict_style(verdict: str) -> str:
    if verdict == "LIKELY_BEACON":
        return "bold red"
    if verdict == "BENIGN_PERIODIC":
        return "bold green"
    return "bold magenta"


def _severity_style(severity: str) -> str:
    if severity == "error":
        return "bold red"
    if severity == "warning":
        return "bold magenta"
    return "blue"


def _retag_rule_number(commands: list[str], target_rule: int) -> list[str]:
    """Replace rule number in VyOS 1.5 forward filter commands when operator overrides --rule."""
    import re

    pattern = re.compile(r"^(set\s+firewall\s+ipv4\s+forward\s+filter\s+rule\s+)\d+(\s+.+)$")
    out: list[str] = []
    for cmd in commands:
        out.append(pattern.sub(rf"\g<1>{target_rule}\g<2>", cmd))
    return out


def _render_analysis_report(
    dataset: str,
    model: str,
    elapsed_s: float,
    usage: dict[str, Any],
    summary: str,
    verdicts: list[LLMVerdict],
    validations: list[VyOSValidationReport],
    parse_notes: list[str],
) -> None:
    """Render a crisp, light-theme-friendly Rich report of LLM verdicts and validation audit."""
    header = (
        f"[bold blue]Dataset:[/bold blue] {dataset}   "
        f"[bold blue]Model:[/bold blue] {model}   "
        f"[bold blue]Latency:[/bold blue] {elapsed_s:.2f}s"
    )
    if usage:
        pt = usage.get("prompt_tokens", "?")
        ct = usage.get("completion_tokens", "?")
        header += f"   [bold blue]Tokens:[/bold blue] {pt} in / {ct} out"

    console.print(
        Panel(
            f"{header}\n\n[bold]Executive Summary:[/bold] {summary or '(none provided)'}",
            title="[bold blue]AI Beacon Triage Report (Zeek + RITA v5 + Local LLM)[/bold blue]",
            border_style="blue",
            box=box.ROUNDED,
        )
    )

    if parse_notes:
        notes_text = "\n".join(f"- {note}" for note in parse_notes)
        console.print(
            Panel(
                notes_text,
                title="[bold magenta]LLM Output Formatting Observations[/bold magenta]",
                border_style="magenta",
                box=box.ROUNDED,
            )
        )

    table = Table(
        title="[bold blue]Flow Verdicts & VyOS 1.5 Command Validation[/bold blue]",
        box=box.SIMPLE_HEAVY,
        header_style="bold blue",
        border_style="dark_cyan",
        show_lines=True,
    )
    table.add_column("Flow (src -> dst)", style="bold", overflow="fold")
    table.add_column("Verdict", overflow="fold")
    table.add_column("Conf", justify="right", no_wrap=True)
    table.add_column("ATT&CK", style="dark_cyan", no_wrap=True)
    table.add_column("VyOS 1.5 Check", overflow="fold")

    for v, val in zip(verdicts, validations):
        v_style = _verdict_style(v.verdict)
        if v.verdict != "LIKELY_BEACON":
            fw_status = (
                "[green]OK (no block)[/green]"
                if val.valid_as_is
                else f"[bold red]FAIL ({val.error_count} err)[/bold red]"
            )
        elif val.valid_as_is:
            fw_status = f"[bold green]VALID (rule {val.rule_num})[/bold green]"
        else:
            fw_status = (
                f"[bold red]MISTAKES ({val.error_count} err, "
                f"{val.warning_count} warn)[/bold red]"
            )

        table.add_row(
            f"{v.src_ip} -> {v.dst_ip}",
            f"[{v_style}]{v.verdict}[/{v_style}]",
            f"{v.confidence:.2f}",
            v.mitre_attack,
            fw_status,
        )

    console.print(table)

    # Per-flow concrete evidence and reasoning (never truncated at 80 columns)
    for v in verdicts:
        v_style = _verdict_style(v.verdict)
        ev_lines = [f"  • {e}" for e in v.evidence]
        if v.reasoning:
            ev_lines.append(f"\n[dark_cyan]Reasoning:[/dark_cyan] {v.reasoning}")
        console.print(
            Panel(
                "\n".join(ev_lines) or "(no evidence listed)",
                title=(
                    f"[bold]{v.src_ip} -> {v.dst_ip}[/bold]  "
                    f"[{v_style}]{v.verdict}[/{v_style}]  "
                    f"[blue]conf={v.confidence:.2f}[/blue]  "
                    f"[dark_cyan]ATT&CK={v.mitre_attack}[/dark_cyan]"
                ),
                border_style="dark_cyan",
                box=box.ROUNDED,
            )
        )

    # Detailed per-flow VyOS command review (showing BOTH raw LLM commands and any mistakes)
    for v, val in zip(verdicts, validations):
        if v.verdict != "LIKELY_BEACON" and not val.issues:
            continue
        lines: list[str] = []
        lines.append("[bold blue]Raw LLM proposed VyOS commands:[/bold blue]")
        if val.raw_commands:
            for c in val.raw_commands:
                lines.append(f"  {c}")
        else:
            lines.append("  [dim](none proposed)[/dim]")

        if val.issues:
            lines.append("\n[bold magenta]Validator findings (honest LLM audit):[/bold magenta]")
            for iss in val.issues:
                sev_style = _severity_style(iss.severity)
                cmd_part = f" | cmd: {iss.command}" if iss.command else ""
                lines.append(
                    f"  [{sev_style}][{iss.severity.upper()} {iss.code}][/{sev_style}] "
                    f"{iss.message}{cmd_part}"
                )

        if not val.valid_as_is and val.normalized_commands:
            lines.append(
                "\n[bold green]Validated normalized VyOS 1.5 alternative (requires explicit approval):[/bold green]"
            )
            for c in val.normalized_commands:
                lines.append(f"  {c}")

        border = "green" if val.valid_as_is else "red"
        console.print(
            Panel(
                "\n".join(lines),
                title=(
                    f"[bold]Containment Review: {v.src_ip} -> {v.dst_ip} "
                    f"({v.verdict})[/bold]"
                ),
                border_style=border,
                box=box.ROUNDED,
            )
        )


def _prompt_human_approval(prompt_text: str, auto_yes: bool) -> bool:
    if auto_yes:
        console.print(
            "[bold magenta]--yes specified: proceeding with automated approval.[/bold magenta]"
        )
        return True
    try:
        answer = input(prompt_text).strip().lower()
    except EOFError:
        console.print(
            "[bold red]No interactive stdin available; aborting apply (use --yes only for automated tests).[/bold red]"
        )
        return False
    return answer in {"y", "yes"}


def _apply_from_validations(
    validations: list[VyOSValidationReport],
    rule_override: int | None,
    auto_yes: bool,
    vyos_host: str | None,
    vyos_user: str | None,
    vyos_password: str | None,
) -> int:
    actionable = [v for v in validations if v.verdict == "LIKELY_BEACON"]
    if not actionable:
        console.print(
            "[bold magenta]No LIKELY_BEACON verdicts found to contain. Nothing applied.[/bold magenta]"
        )
        return 1

    mgr = VyOSFirewallManager(
        host=vyos_host,
        username=vyos_user,
        password=vyos_password,
    )

    next_rule = rule_override
    applied_any = False

    for val in actionable:
        target_rule = next_rule if next_rule is not None else (val.rule_num or 100)
        if next_rule is not None:
            next_rule += 1

        if val.valid_as_is and val.cleaned_commands:
            cmds_to_apply = _retag_rule_number(val.cleaned_commands, target_rule)
            source_label = "LLM-proposed VyOS 1.5 commands (passed validation)"
        else:
            if not val.normalized_commands:
                console.print(
                    f"[bold red]Cannot apply containment for {val.src_ip} -> {val.dst_ip}: "
                    "validation failed and no safe normalized rule is available.[/bold red]"
                )
                return 1
            cmds_to_apply = _retag_rule_number(val.normalized_commands, target_rule)
            source_label = (
                "NORMALIZED VyOS 1.5 commands (LLM raw proposal had validation errors shown above)"
            )

        body_lines = [
            f"[bold blue]Target router:[/bold blue] vyos-r1 ({mgr.host})",
            f"[bold blue]Flow to block:[/bold blue] {val.src_ip} -> {val.dst_ip} (rule {target_rule})",
            f"[bold blue]Command source:[/bold blue] {source_label}",
            "",
            "[bold]Exact VyOS 1.5 commands to configure, commit, and save:[/bold]",
            *[f"  {c}" for c in cmds_to_apply],
        ]
        if val.issues:
            body_lines.append("")
            body_lines.append("[bold magenta]Caught validation notes/errors on raw LLM output:[/bold magenta]")
            for iss in val.issues:
                body_lines.append(f"  - [{iss.severity.upper()} {iss.code}] {iss.message}")

        console.print(
            Panel(
                "\n".join(body_lines),
                title="[bold red]Human Approval Gate: VyOS 1.5 Containment[/bold red]",
                border_style="red",
                box=box.ROUNDED,
            )
        )

        if not _prompt_human_approval(
            f"Apply containment rule {target_rule} on vyos-r1? [y/N]: ",
            auto_yes=auto_yes,
        ):
            console.print("[bold magenta]Operator declined; rule NOT applied.[/bold magenta]")
            continue

        result = mgr.apply_commands(cmds_to_apply)
        applied_any = True
        console.print(
            Panel(
                result["firewall_table"],
                title=(
                    f"[bold green]Applied & Saved Rule {target_rule} on vyos-r1 ({mgr.host})[/bold green]"
                ),
                border_style="green",
                box=box.ROUNDED,
            )
        )

    return 0 if applied_any else 1


def _open_maybe_gz(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", errors="replace")
    return path.open("r", encoding="utf-8", errors="replace")


def _parse_zeek_log_file(path: Path, since_ts: float) -> list[dict[str, Any]]:
    """Parse either JSON-lines or standard Zeek TSV log entries with ts >= since_ts."""
    records: list[dict[str, Any]] = []
    fields: list[str] | None = None
    sep = "\t"
    unset_field = "-"

    try:
        with _open_maybe_gz(path) as fh:
            for raw_line in fh:
                line = raw_line.rstrip("\r\n")
                if not line:
                    continue
                if line.startswith("{"):
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    try:
                        ts = float(obj.get("ts", 0.0))
                    except (TypeError, ValueError):
                        continue
                    if ts >= since_ts:
                        records.append(obj)
                    continue

                if line.startswith("#separator "):
                    sep_raw = line.split(" ", 1)[1].strip()
                    if sep_raw == "\\x09":
                        sep = "\t"
                    else:
                        sep = sep_raw.encode("utf-8").decode("unicode_escape")
                    continue
                if line.startswith("#unset_field"):
                    parts = line.split(sep)
                    if len(parts) >= 2:
                        unset_field = parts[1]
                    continue
                if line.startswith("#fields"):
                    parts = line.split(sep)
                    fields = parts[1:]
                    continue
                if line.startswith("#"):
                    continue
                if not fields:
                    continue

                vals = line.split(sep)
                if len(vals) < len(fields):
                    continue
                row = {
                    k: (None if v == unset_field else v)
                    for k, v in zip(fields, vals)
                }
                try:
                    ts = float(row.get("ts") or 0.0)
                except (TypeError, ValueError):
                    continue
                if ts >= since_ts:
                    records.append(row)
    except OSError:
        return []

    return records


def _resolve_zeek_log_dir(explicit_dir: str | None) -> Path:
    if explicit_dir:
        p = Path(explicit_dir).expanduser()
        if p.is_dir():
            return p
        raise FileNotFoundError(f"Zeek log directory not found: {p}")
    for candidate in DEFAULT_ZEEK_LOG_DIRS:
        if candidate.is_dir() and any(candidate.glob("conn*.log*")):
            return candidate
    for candidate in DEFAULT_ZEEK_LOG_DIRS:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError(
        "Could not locate Zeek live log directory. Pass --zeek-log-dir explicitly."
    )


def _collect_fresh_zeek_records(
    log_dir: Path, prefix: str, since_ts: float
) -> list[dict[str, Any]]:
    """Collect Zeek records for conn/http written on or after since_ts across live & recently rotated files."""
    files: list[Path] = []
    for pattern in (f"{prefix}.log", f"{prefix}.*.log", f"{prefix}.*.log.gz"):
        for p in log_dir.glob(pattern):
            try:
                if p.is_file() and p.stat().st_mtime >= since_ts - 15:
                    files.append(p)
            except OSError:
                continue
    # Also scan one level down (e.g. dated rotation directories)
    for sub in log_dir.iterdir():
        if not sub.is_dir():
            continue
        for pattern in (f"{prefix}.log", f"{prefix}.*.log", f"{prefix}.*.log.gz"):
            for p in sub.glob(pattern):
                try:
                    if p.is_file() and p.stat().st_mtime >= since_ts - 15:
                        files.append(p)
                except OSError:
                    continue

    # Deduplicate by resolved path and collect records
    seen_paths: set[Path] = set()
    all_records: list[dict[str, Any]] = []
    for p in sorted(files):
        rp = p.resolve()
        if rp in seen_paths:
            continue
        seen_paths.add(rp)
        all_records.extend(_parse_zeek_log_file(rp, since_ts=since_ts))
    return all_records


def _summarize_flow_window(
    conn_rows: list[dict[str, Any]],
    http_rows: list[dict[str, Any]],
    src_ip: str | None,
    dst_ip: str,
) -> dict[str, Any]:
    matched_conn = [
        r
        for r in conn_rows
        if r.get("id.resp_h") == dst_ip
        and (src_ip is None or r.get("id.orig_h") == src_ip)
    ]
    matched_http = [
        r
        for r in http_rows
        if r.get("id.resp_h") == dst_ip
        and (src_ip is None or r.get("id.orig_h") == src_ip)
    ]

    state_counts: dict[str, int] = {}
    sf_count = 0
    failed_count = 0
    for r in matched_conn:
        st = str(r.get("conn_state") or "UNKNOWN")
        state_counts[st] = state_counts.get(st, 0) + 1
        if st == "SF":
            sf_count += 1
        elif st in FAILED_CONN_STATES:
            failed_count += 1

    status_counts: dict[str, int] = {}
    http_200 = 0
    for r in matched_http:
        code = str(r.get("status_code") or "NONE")
        status_counts[code] = status_counts.get(code, 0) + 1
        if code == "200":
            http_200 += 1

    return {
        "src_ip": src_ip or "*",
        "dst_ip": dst_ip,
        "conn_total": len(matched_conn),
        "conn_sf": sf_count,
        "conn_failed": failed_count,
        "conn_states": state_counts,
        "http_total": len(matched_http),
        "http_200": http_200,
        "http_status_codes": status_counts,
    }


def cmd_health(args: argparse.Namespace) -> int:
    try:
        cfg, redactor = load_llm_config(env_file=args.env_file)
        client = OpenAICompatClient(cfg, redactor)
        info = client.healthcheck()
    except (FileNotFoundError, LLMClientError) as exc:
        console.print(f"[bold red]Healthcheck failed:[/bold red] {exc}")
        return 1

    console.print(
        Panel(
            f"[bold green]LLM endpoint reachable[/bold green]\n"
            f"[bold blue]Configured model:[/bold blue] {info['configured_model']}\n"
            f"[bold blue]Served models:[/bold blue] {', '.join(info['served_models']) or '(none listed)'}",
            title="[bold blue]LLM Healthcheck (URL & key redacted)[/bold blue]",
            border_style="green",
            box=box.ROUNDED,
        )
    )
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    input_path = Path(args.input).expanduser()
    if not input_path.is_file():
        console.print(f"[bold red]Input RITA export JSON not found:[/bold red] {input_path}")
        return 1

    raw_export = json.loads(input_path.read_text(encoding="utf-8"))
    export_payload = normalize_rita_export(raw_export)
    if not export_payload.candidates:
        console.print("[bold red]No candidate flows found in input JSON.[/bold red]")
        return 1

    try:
        cfg, redactor = load_llm_config(
            env_file=args.env_file,
            timeout_seconds=args.timeout,
            max_retries=args.retries,
        )
        client = OpenAICompatClient(cfg, redactor)
    except (FileNotFoundError, LLMClientError) as exc:
        console.print(f"[bold red]LLM configuration error:[/bold red] {exc}")
        return 1

    user_prompt = build_user_prompt(
        export_payload=export_payload,
        rule_start=args.rule_start,
        max_candidates=args.max_candidates,
    )

    console.print(
        f"[bold blue]Sending {min(len(export_payload.candidates), args.max_candidates)} "
        f"RITA+Zeek candidate flow(s) to {client.model} "
        f"(enable_thinking=false)...[/bold blue]"
    )

    def _on_retry(attempt: int, max_attempts: int, delay: float, reason: str) -> None:
        console.print(
            f"[bold magenta]Retry {attempt}/{max_attempts} after {delay:.0f}s: "
            f"{redactor.redact(reason)}[/bold magenta]"
        )

    try:
        llm_result = client.chat_completion(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=args.temperature,
            max_tokens=args.max_tokens,
            on_retry=_on_retry,
        )
    except LLMClientError as exc:
        console.print(f"[bold red]LLM call failed:[/bold red] {exc}")
        return 1

    try:
        envelope, parse_notes = parse_llm_verdicts(llm_result.raw_content)
    except Exception as exc:
        err_msg = redactor.redact(str(exc))
        console.print(f"[bold red]Failed to parse LLM JSON output:[/bold red] {err_msg}")
        if args.save_json:
            failure_doc = {
                "generated_at": _utc_now_iso(),
                "dataset": export_payload.dataset,
                "model": llm_result.model,
                "elapsed_seconds": llm_result.elapsed_seconds,
                "finish_reason": llm_result.finish_reason,
                "usage": llm_result.usage,
                "parse_error": err_msg,
                "raw_llm_response": redactor.redact(llm_result.raw_content),
            }
            out_path = Path(args.save_json).expanduser()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(failure_doc, indent=2), encoding="utf-8")
            console.print(f"[blue]Saved raw failure response to {out_path}[/blue]")
        return 1

    validations: list[VyOSValidationReport] = []
    next_rule = args.rule_start
    for verdict in envelope.verdicts:
        report = validate_vyos_commands(
            verdict=verdict,
            default_rule_num=next_rule,
        )
        validations.append(report)
        if verdict.verdict == "LIKELY_BEACON":
            next_rule = (report.rule_num or next_rule) + 1

    _render_analysis_report(
        dataset=export_payload.dataset,
        model=llm_result.model,
        elapsed_s=llm_result.elapsed_seconds,
        usage=llm_result.usage,
        summary=envelope.summary,
        verdicts=envelope.verdicts,
        validations=validations,
        parse_notes=parse_notes,
    )

    # Build enriched, strictly redacted JSON artifact for honest reporting & downstream apply
    saved_verdicts: list[dict[str, Any]] = []
    for v, val in zip(envelope.verdicts, validations):
        v_dict = v.model_dump()
        v_dict["validation_warnings"] = [
            f"[{i.severity.upper()} {i.code}] {i.message}" for i in val.issues
        ]
        v_dict["validation"] = val.model_dump()
        saved_verdicts.append(v_dict)

    output_doc = redactor.redact_obj(
        {
            "generated_at": _utc_now_iso(),
            "dataset": export_payload.dataset,
            "model": llm_result.model,
            "chat_template_kwargs": {"enable_thinking": False},
            "elapsed_seconds": llm_result.elapsed_seconds,
            "attempts": llm_result.attempts,
            "usage": llm_result.usage,
            "finish_reason": llm_result.finish_reason,
            "summary": envelope.summary,
            "parse_notes": parse_notes,
            "verdicts": saved_verdicts,
            "raw_llm_response": llm_result.raw_content,
            "prompts": {
                "system_prompt": SYSTEM_PROMPT,
                "user_prompt": user_prompt,
            },
        }
    )

    if args.save_json:
        out_path = Path(args.save_json).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(output_doc, indent=2), encoding="utf-8")
        console.print(f"[bold green]Saved redacted triage JSON to:[/bold green] {out_path}")

    if args.apply:
        return _apply_from_validations(
            validations=validations,
            rule_override=None,
            auto_yes=args.yes,
            vyos_host=args.vyos_host,
            vyos_user=args.vyos_user,
            vyos_password=args.vyos_password,
        )
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    if args.input:
        path = Path(args.input).expanduser()
        if not path.is_file():
            console.print(f"[bold red]Triage JSON not found:[/bold red] {path}")
            return 1
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_verdicts = data.get("verdicts") or []
        validations: list[VyOSValidationReport] = []
        for idx, item in enumerate(raw_verdicts):
            verdict = LLMVerdict.model_validate(item)
            if args.src_ip and verdict.src_ip != args.src_ip:
                continue
            if args.dst_ip and verdict.dst_ip != args.dst_ip:
                continue
            rule_num = (args.rule + idx) if args.rule is not None else (100 + idx)
            if isinstance(item.get("validation"), dict):
                val = VyOSValidationReport.model_validate(item["validation"])
            else:
                val = validate_vyos_commands(verdict, default_rule_num=rule_num)
            validations.append(val)
        return _apply_from_validations(
            validations=validations,
            rule_override=args.rule,
            auto_yes=args.yes,
            vyos_host=args.vyos_host,
            vyos_user=args.vyos_user,
            vyos_password=args.vyos_password,
        )

    if not args.src_ip or not args.dst_ip:
        console.print(
            "[bold red]Provide either --input <triage_result.json> or both --src-ip and --dst-ip.[/bold red]"
        )
        return 1

    rule_num = args.rule if args.rule is not None else 100
    cmds = build_canonical_vyos15_commands(
        rule_num=rule_num,
        src_ip=args.src_ip,
        dst_ip=args.dst_ip,
        description=args.description,
    )
    console.print(
        Panel(
            "\n".join(
                [
                    f"[bold blue]Flow to block:[/bold blue] {args.src_ip} -> {args.dst_ip} (rule {rule_num})",
                    "",
                    "[bold]Exact VyOS 1.5 commands:[/bold]",
                    *[f"  {c}" for c in cmds],
                ]
            ),
            title="[bold red]Human Approval Gate: Manual VyOS 1.5 Containment[/bold red]",
            border_style="red",
            box=box.ROUNDED,
        )
    )
    if not _prompt_human_approval(
        f"Apply containment rule {rule_num} on vyos-r1? [y/N]: ",
        auto_yes=args.yes,
    ):
        console.print("[bold magenta]Operator declined; rule NOT applied.[/bold magenta]")
        return 1

    try:
        mgr = VyOSFirewallManager(
            host=args.vyos_host,
            username=args.vyos_user,
            password=args.vyos_password,
        )
        res = mgr.apply_commands(cmds)
    except VyOSFirewallError as exc:
        console.print(f"[bold red]VyOS apply failed:[/bold red] {exc}")
        return 1

    console.print(
        Panel(
            res["firewall_table"],
            title=f"[bold green]Applied & Saved Rule {rule_num} on vyos-r1[/bold green]",
            border_style="green",
            box=box.ROUNDED,
        )
    )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    try:
        log_dir = _resolve_zeek_log_dir(args.zeek_log_dir)
    except FileNotFoundError as exc:
        console.print(f"[bold red]{exc}[/bold red]")
        return 1

    mgr = VyOSFirewallManager(
        host=args.vyos_host,
        username=args.vyos_user,
        password=args.vyos_password,
    )

    try:
        before_fw = mgr.show_firewall()
    except VyOSFirewallError as exc:
        console.print(f"[bold red]Failed to read vyos-r1 firewall counters:[/bold red] {exc}")
        return 1

    before_rule = before_fw["counters"].get(str(args.rule))
    if before_rule is None:
        console.print(
            f"[bold red]Containment rule {args.rule} is NOT active on vyos-r1.[/bold red]"
        )
        return 1

    before_pkts = int(before_rule["packets"])
    before_bytes = int(before_rule["bytes"])

    window_start = time.time()
    console.print(
        f"[bold blue]Verification window started ({args.window}s):[/bold blue] "
        f"rule {args.rule} baseline = {before_pkts} pkts / {before_bytes} bytes; "
        f"sampling fresh Zeek logs in {log_dir}..."
    )
    time.sleep(args.window)

    # Brief settle time for Zeek to flush conn.log / http.log entries from the window
    time.sleep(5)

    try:
        after_fw = mgr.show_firewall()
    except VyOSFirewallError as exc:
        console.print(f"[bold red]Failed to read post-window vyos-r1 counters:[/bold red] {exc}")
        return 1

    after_rule = after_fw["counters"].get(str(args.rule))
    after_pkts = int(after_rule["packets"]) if after_rule else before_pkts
    after_bytes = int(after_rule["bytes"]) if after_rule else before_bytes
    delta_pkts = after_pkts - before_pkts
    delta_bytes = after_bytes - before_bytes

    conn_rows = _collect_fresh_zeek_records(log_dir, "conn", since_ts=window_start)
    http_rows = _collect_fresh_zeek_records(log_dir, "http", since_ts=window_start)

    beacon_stats = _summarize_flow_window(conn_rows, http_rows, args.src_ip, args.dst_ip)
    normal_stats = _summarize_flow_window(conn_rows, http_rows, None, args.normal_dst)
    benign_stats = _summarize_flow_window(conn_rows, http_rows, None, args.benign_dst)

    fw_ok = delta_pkts > 0
    beacon_blocked_ok = (
        beacon_stats["http_200"] == 0
        and beacon_stats["conn_sf"] == 0
        and (beacon_stats["conn_failed"] > 0 or delta_pkts > 0)
    )
    normal_ok = normal_stats["http_200"] > 0 or normal_stats["conn_sf"] > 0
    benign_ok = benign_stats["http_200"] > 0 or benign_stats["conn_sf"] > 0
    overall_ok = fw_ok and beacon_blocked_ok and normal_ok and benign_ok

    table = Table(
        title="[bold blue]Post-Containment Verification (Fresh Zeek Logs + VyOS Counters)[/bold blue]",
        box=box.SIMPLE_HEAVY,
        header_style="bold blue",
        border_style="dark_cyan",
        show_lines=True,
    )
    table.add_column("Check", style="bold")
    table.add_column("Observed Telemetry")
    table.add_column("Status", no_wrap=True)

    table.add_row(
        f"vyos-r1 rule {args.rule} counters",
        f"{before_pkts} -> {after_pkts} pkts (+{delta_pkts}), "
        f"{before_bytes} -> {after_bytes} bytes (+{delta_bytes})",
        "[bold green]PASS[/bold green]" if fw_ok else "[bold red]FAIL[/bold red]",
    )
    table.add_row(
        f"Beacon ({args.src_ip} -> {args.dst_ip})",
        f"conn_states={beacon_stats['conn_states']}, "
        f"failed={beacon_stats['conn_failed']}, SF={beacon_stats['conn_sf']}, "
        f"HTTP 200={beacon_stats['http_200']}",
        "[bold green]BLOCKED[/bold green]" if beacon_blocked_ok else "[bold red]FAIL[/bold red]",
    )
    table.add_row(
        f"Normal portal (* -> {args.normal_dst})",
        f"conn_states={normal_stats['conn_states']}, "
        f"SF={normal_stats['conn_sf']}, HTTP 200={normal_stats['http_200']}",
        "[bold green]ALLOW OK[/bold green]" if normal_ok else "[bold red]FAIL[/bold red]",
    )
    table.add_row(
        f"Benign periodic (* -> {args.benign_dst})",
        f"conn_states={benign_stats['conn_states']}, "
        f"SF={benign_stats['conn_sf']}, HTTP 200={benign_stats['http_200']}",
        "[bold green]ALLOW OK[/bold green]" if benign_ok else "[bold red]FAIL[/bold red]",
    )

    console.print(table)
    console.print(
        Panel(
            after_fw["table_output"],
            title="[bold blue]vyos-r1 Firewall Counters After Verification Window[/bold blue]",
            border_style="blue",
            box=box.ROUNDED,
        )
    )

    verify_doc = {
        "verified_at": _utc_now_iso(),
        "window_seconds": args.window,
        "zeek_log_dir": str(log_dir),
        "rule_num": args.rule,
        "vyos_counters": {
            "before_packets": before_pkts,
            "after_packets": after_pkts,
            "delta_packets": delta_pkts,
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "delta_bytes": delta_bytes,
        },
        "beacon": beacon_stats,
        "normal_portal": normal_stats,
        "benign_periodic": benign_stats,
        "overall_pass": overall_ok,
    }
    if args.save_json:
        out_path = Path(args.save_json).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(verify_doc, indent=2), encoding="utf-8")
        console.print(f"[bold green]Saved verification JSON to:[/bold green] {out_path}")

    return 0 if overall_ok else 1


def cmd_rollback(args: argparse.Namespace) -> int:
    mgr = VyOSFirewallManager(
        host=args.vyos_host,
        username=args.vyos_user,
        password=args.vyos_password,
    )
    try:
        res = mgr.rollback_block(args.rule)
    except VyOSFirewallError as exc:
        console.print(f"[bold red]Rollback failed on vyos-r1:[/bold red] {exc}")
        return 1

    status_msg = (
        f"Removed containment rule {args.rule}, committed, and saved on vyos-r1."
        if res["existed"]
        else f"Containment rule {args.rule} was not present on vyos-r1 (already clean)."
    )
    console.print(
        Panel(
            f"[bold green]{status_msg}[/bold green]\n\n{res['firewall_table']}",
            title=f"[bold blue]Rollback Result (vyos-r1 rule {args.rule})[/bold blue]",
            border_style="green",
            box=box.ROUNDED,
        )
    )

    if args.verify_restore:
        try:
            log_dir = _resolve_zeek_log_dir(args.zeek_log_dir)
        except FileNotFoundError as exc:
            console.print(f"[bold red]{exc}[/bold red]")
            return 1
        window_start = time.time()
        console.print(
            f"[bold blue]Verifying connectivity restore over {args.window}s "
            f"in {log_dir}...[/bold blue]"
        )
        time.sleep(args.window + 3)
        conn_rows = _collect_fresh_zeek_records(log_dir, "conn", since_ts=window_start)
        http_rows = _collect_fresh_zeek_records(log_dir, "http", since_ts=window_start)
        restored = _summarize_flow_window(conn_rows, http_rows, args.src_ip, args.dst_ip)
        ok = restored["http_200"] > 0 or restored["conn_sf"] > 0
        color = "bold green" if ok else "bold red"
        console.print(
            f"[{color}]Restore check ({args.src_ip} -> {args.dst_ip}): "
            f"SF={restored['conn_sf']}, HTTP 200={restored['http_200']}, "
            f"states={restored['conn_states']}[/{color}]"
        )
        return 0 if ok else 1

    return 0


def cmd_show_fw(args: argparse.Namespace) -> int:
    mgr = VyOSFirewallManager(
        host=args.vyos_host,
        username=args.vyos_user,
        password=args.vyos_password,
    )
    try:
        res = mgr.show_firewall()
    except VyOSFirewallError as exc:
        console.print(f"[bold red]Failed to query vyos-r1:[/bold red] {exc}")
        return 1

    cfg_text = "\n".join(res["config_commands"]) or "(no forward filter commands)"
    console.print(
        Panel(
            f"[bold blue]Active counters:[/bold blue]\n{res['table_output']}\n\n"
            f"[bold blue]Configuration commands:[/bold blue]\n{cfg_text}",
            title=f"[bold blue]vyos-r1 ({res['host']}) firewall ipv4 forward filter[/bold blue]",
            border_style="blue",
            box=box.ROUNDED,
        )
    )
    return 0


def _add_vyos_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--vyos-host", default=None, help="VyOS router IP (default: 10.20.0.1)")
    parser.add_argument("--vyos-user", default=None, help="VyOS SSH username (default: vyos)")
    parser.add_argument(
        "--vyos-password",
        default=None,
        help="VyOS SSH password (defaults to LAB_DEVICE_PASSWORD env var)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="triage.py",
        description="AI Beacon Triage (Zeek + RITA v5 + qwen4-35b-a3b) and VyOS 1.5 Containment CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # health
    p_health = sub.add_parser("health", help="Check LLM endpoint health (redacted)")
    p_health.add_argument("--env-file", default=None, help="Path to .env file")
    p_health.set_defaults(func=cmd_health)

    # analyze
    p_analyze = sub.add_parser("analyze", help="Triage RITA+Zeek export JSON with local LLM")
    p_analyze.add_argument("--input", "-i", required=True, help="Path to RITA+Zeek export JSON")
    p_analyze.add_argument("--env-file", default=None, help="Path to .env file")
    p_analyze.add_argument("--save-json", "-o", default=None, help="Save redacted triage JSON")
    p_analyze.add_argument("--rule-start", type=int, default=100, help="Starting VyOS rule number (100-199)")
    p_analyze.add_argument("--max-candidates", type=int, default=10, help="Max flows to send to LLM")
    p_analyze.add_argument("--temperature", type=float, default=0.1, help="LLM temperature")
    p_analyze.add_argument("--max-tokens", type=int, default=4096, help="LLM max_tokens")
    p_analyze.add_argument("--timeout", type=int, default=120, help="HTTP timeout per attempt (s)")
    p_analyze.add_argument("--retries", type=int, default=5, help="Max exponential-backoff attempts")
    p_analyze.add_argument(
        "--apply",
        action="store_true",
        help="Prompt for human approval and apply containment on vyos-r1 after analysis",
    )
    p_analyze.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt (automated testing only)",
    )
    _add_vyos_args(p_analyze)
    p_analyze.set_defaults(func=cmd_analyze)

    # apply
    p_apply = sub.add_parser("apply", help="Apply approved containment rule on vyos-r1")
    p_apply.add_argument(
        "--input",
        "--from-json",
        dest="input",
        default=None,
        help="Path to saved triage JSON from `analyze --save-json`",
    )
    p_apply.add_argument(
        "--rule",
        "--rule-num",
        dest="rule",
        type=int,
        default=100,
        help="VyOS 1.5 rule number in 100-199 (default: 100)",
    )
    p_apply.add_argument("--src-ip", default=None, help="Manual mode: source IPv4 to block")
    p_apply.add_argument("--dst-ip", default=None, help="Manual mode: destination IPv4 to block")
    p_apply.add_argument("--description", default=None, help="Manual mode: rule description")
    p_apply.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt (automated testing only)",
    )
    _add_vyos_args(p_apply)
    p_apply.set_defaults(func=cmd_apply)

    # verify
    p_verify = sub.add_parser("verify", help="Verify beacon block via fresh Zeek logs & VyOS counters")
    p_verify.add_argument(
        "--rule",
        "--rule-num",
        dest="rule",
        type=int,
        default=100,
        help="VyOS 1.5 containment rule number (default: 100)",
    )
    p_verify.add_argument("--src-ip", default="10.20.0.10", help="Beacon source IP (default: 10.20.0.10)")
    p_verify.add_argument("--dst-ip", default="198.51.100.10", help="Beacon destination IP (default: 198.51.100.10)")
    p_verify.add_argument("--normal-dst", default="198.51.100.20", help="Normal portal IP (default: 198.51.100.20)")
    p_verify.add_argument("--benign-dst", default="198.51.100.30", help="Benign periodic IP (default: 198.51.100.30)")
    p_verify.add_argument("--window", type=int, default=50, help="Fresh Zeek sampling window in seconds (default: 50)")
    p_verify.add_argument("--zeek-log-dir", default=None, help="Live Zeek log directory")
    p_verify.add_argument("--save-json", default=None, help="Save verification JSON output")
    _add_vyos_args(p_verify)
    p_verify.set_defaults(func=cmd_verify)

    # rollback
    p_rollback = sub.add_parser("rollback", help="Remove containment rule from vyos-r1")
    p_rollback.add_argument(
        "--rule",
        "--rule-num",
        dest="rule",
        type=int,
        default=100,
        help="VyOS 1.5 containment rule number to delete (default: 100)",
    )
    p_rollback.add_argument(
        "--verify-restore",
        action="store_true",
        help="Sample fresh Zeek logs after rollback to confirm beacon resumes",
    )
    p_rollback.add_argument("--src-ip", default="10.20.0.10", help="Beacon source IP for --verify-restore")
    p_rollback.add_argument("--dst-ip", default="198.51.100.10", help="Beacon dest IP for --verify-restore")
    p_rollback.add_argument("--window", type=int, default=35, help="Restore check window in seconds (default: 35)")
    p_rollback.add_argument("--zeek-log-dir", default=None, help="Live Zeek log directory")
    _add_vyos_args(p_rollback)
    p_rollback.set_defaults(func=cmd_rollback)

    # show-fw
    p_show = sub.add_parser("show-fw", help="Show current vyos-r1 firewall ipv4 forward filter")
    _add_vyos_args(p_show)
    p_show.set_defaults(func=cmd_show_fw)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        console.print("\n[bold magenta]Interrupted by operator.[/bold magenta]")
        return 130
    except Exception as exc:
        # Final safety net: redact any secret/URL even on unexpected exceptions
        redactor = SecretRedactor()
        try:
            _, redactor = load_llm_config()
        except Exception:
            pass
        console.print(f"[bold red]Unexpected error:[/bold red] {redactor.redact(str(exc))}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
