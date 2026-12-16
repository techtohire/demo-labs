#!/usr/bin/env python3
"""AI Change Copilot CLI using Nornir + NAPALM + local qwen4-35b-a3b."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure sibling imports work whether invoked as `python copilot/copilot.py` or `-m copilot.copilot`.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from llm_client import LLMClient, LLMClientError, Redactor, extract_json_object  # noqa: E402
from napalm_ops import (  # noqa: E402
    commit_config,
    discard_candidates,
    dry_run_config,
    extract_added_bgp_neighbors,
    get_inventory_context_data,
    init_nornir,
    rollback_devices,
    run_post_checks,
)
from prompts import (  # noqa: E402
    build_draft_messages,
    build_retry_messages,
    build_review_messages,
    format_inventory_context,
)


def _banner(title: str) -> str:
    line = "=" * 72
    return f"\n{line}\n{title}\n{line}"


class TranscriptLogger:
    """Captures redacted stdout text and structured JSON run records."""

    def __init__(self, redactor: Redactor) -> None:
        self.redactor = redactor
        self.lines: List[str] = []
        self.record: Dict[str, Any] = {
            "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "steps": [],
        }

    def emit(self, text: str = "") -> None:
        safe = self.redactor.redact(text)
        print(safe, flush=True)
        self.lines.append(safe)

    def set_field(self, key: str, value: Any) -> None:
        self.record[key] = self.redactor.redact_obj(value)

    def add_step(self, name: str, data: Any) -> None:
        self.record["steps"].append(
            {
                "step": name,
                "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "data": self.redactor.redact_obj(data),
            }
        )

    def save(self, log_dir: str | Path, prefix: str) -> tuple[Path, Path]:
        out_dir = Path(log_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_prefix = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in prefix)
        txt_path = out_dir / f"{safe_prefix}_{stamp}.txt"
        json_path = out_dir / f"{safe_prefix}_{stamp}.json"

        txt_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")
        json_path.write_text(
            json.dumps(self.redactor.redact_obj(self.record), indent=2) + "\n",
            encoding="utf-8",
        )
        return txt_path, json_path


def _load_ticket(args: argparse.Namespace) -> tuple[str, str]:
    if args.ticket:
        p = Path(args.ticket)
        if not p.is_file():
            raise FileNotFoundError(f"Ticket file not found: {p}")
        return p.stem, p.read_text(encoding="utf-8").strip()
    if args.ticket_text:
        return "inline_ticket", args.ticket_text.strip()
    raise ValueError("Provide --ticket <file>, --ticket-text <text>, or --health-check")


def _parse_draft_response(raw_content: str, valid_hosts: List[str]) -> Dict[str, Any]:
    parsed = extract_json_object(raw_content)
    commands_map = parsed.get("commands")
    if not isinstance(commands_map, dict) or not commands_map:
        raise ValueError("LLM draft JSON missing non-empty 'commands' object")

    cleaned_commands: Dict[str, List[str]] = {}
    for host, cmds in commands_map.items():
        if host not in valid_hosts:
            raise ValueError(f"LLM targeted unknown host '{host}' (valid: {valid_hosts})")
        if not isinstance(cmds, list) or not all(isinstance(c, str) and c.strip() for c in cmds):
            raise ValueError(f"LLM returned invalid command list for host '{host}'")
        cleaned_commands[host] = [c.strip() for c in cmds]

    targets = [h for h in (parsed.get("target_devices") or list(cleaned_commands.keys())) if h in cleaned_commands]
    if not targets:
        targets = list(cleaned_commands.keys())

    return {
        "target_devices": targets,
        "summary": str(parsed.get("summary") or "").strip(),
        "commands": cleaned_commands,
        "notes": str(parsed.get("notes") or "").strip(),
    }


def _parse_review_response(raw_content: str) -> Dict[str, Any]:
    parsed = extract_json_object(raw_content)
    verdict = str(parsed.get("verdict") or "").strip().upper()
    if verdict not in ("SAFE", "RISKY"):
        raise ValueError(f"Unexpected LLM review verdict: {verdict!r}")
    reason = str(parsed.get("reason") or "").strip()
    impacted = parsed.get("impacted_services") or []
    if not isinstance(impacted, list):
        impacted = [str(impacted)]
    return {
        "verdict": verdict,
        "reason": reason,
        "impacted_services": [str(x) for x in impacted],
    }


def _format_postcheck_summary(post_res: Dict[str, Any]) -> str:
    lines: List[str] = []
    for host_name, hdata in post_res["hosts"].items():
        status = "PASS" if hdata["passed"] else "FAIL"
        lines.append(f"Host {host_name}: {status}")
        bgp = hdata["bgp"]
        lines.append(f"  BGP neighbors ({'PASS' if bgp['passed'] else 'FAIL'}, polls={bgp['attempts']}):")
        if bgp["peers"]:
            for peer_ip, pinfo in bgp["peers"].items():
                state = "UP" if pinfo["is_up"] else "DOWN"
                lines.append(
                    f"    - {peer_ip} (AS {pinfo['remote_as']}): {state} "
                    f"(uptime={pinfo['uptime']}s, desc={pinfo.get('description') or '-'})"
                )
        else:
            lines.append("    - (no peers returned)")
        for fail in bgp["failures"]:
            lines.append(f"    ! {fail}")

        ifaces = hdata["interfaces"]
        lines.append(f"  Interfaces ({'PASS' if ifaces['passed'] else 'FAIL'}):")
        for ifname, iinfo in ifaces["interfaces"].items():
            lines.append(f"    - {ifname}: up={iinfo['is_up']}, enabled={iinfo['is_enabled']}")
        for fail in ifaces["failures"]:
            lines.append(f"    ! {fail}")

        pings = hdata["ping"]
        lines.append(f"  Ping checks ({'PASS' if pings['passed'] else 'FAIL'}):")
        for dest, pinfo in pings["targets"].items():
            if pinfo.get("passed"):
                lines.append(
                    f"    - {dest}: PASS (sent={pinfo.get('probes_sent')}, "
                    f"loss={pinfo.get('packet_loss')}, avg_rtt={pinfo.get('rtt_avg')}ms)"
                )
            else:
                lines.append(f"    - {dest}: FAIL ({pinfo.get('error') or '100% loss'})")
    return "\n".join(lines)


def _prompt_human_approval(auto_decision: Optional[str], log: TranscriptLogger) -> bool:
    if auto_decision == "approve":
        log.emit("Approve commit? [y/N]: y  (auto-decision=approve)")
        return True
    if auto_decision == "reject":
        log.emit("Approve commit? [y/N]: n  (auto-decision=reject)")
        return False
    try:
        answer = input("Approve commit? [y/N]: ").strip().lower()
    except EOFError:
        answer = "n"
    log.lines.append(f"Approve commit? [y/N]: {answer or 'n'}")
    return answer in ("y", "yes")


def _run_health_check(client: LLMClient, log: TranscriptLogger) -> int:
    log.emit(_banner("LLM ENDPOINT HEALTH CHECK (REDACTED)"))
    info = client.health_check()
    log.add_step("health_check", info)
    log.emit(f"HTTP Status      : {info['status_code']}")
    log.emit(f"Configured Model : {info['configured_model']}")
    log.emit(f"Model Available  : {info['model_available']}")
    log.emit(f"Served Models    : {', '.join(info['models']) or '(none)'}")
    log.emit(f"Latency          : {info['latency_seconds']}s")
    log.set_field("final_outcome", "HEALTH_OK" if info["ok"] else "HEALTH_FAILED")
    return 0 if info["ok"] else 1


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AI Change Copilot (Nornir + NAPALM + local qwen4-35b-a3b)"
    )
    parser.add_argument("--ticket", help="Path to plain-English change ticket file")
    parser.add_argument("--ticket-text", help="Inline plain-English change ticket text")
    parser.add_argument(
        "--env-file",
        help="Path to .env file (default: COPILOT_ENV_FILE or ~/copilot-lab/.env)",
    )
    parser.add_argument(
        "--inventory",
        default=str(_THIS_DIR / "inventory" / "config.yaml"),
        help="Path to Nornir inventory config.yaml",
    )
    parser.add_argument(
        "--max-draft-retries",
        type=int,
        default=2,
        help="Max retries feeding real VyOS dry-run syntax errors back to the LLM (default: 2)",
    )
    parser.add_argument(
        "--bgp-wait",
        type=int,
        default=30,
        help="Max seconds to wait for BGP peers to reach Established in post-checks (default: 30)",
    )
    parser.add_argument(
        "--auto-decision",
        choices=("approve", "reject"),
        default=None,
        help="Non-interactive approval decision for automated test harnesses only (default: interactive prompt)",
    )
    parser.add_argument(
        "--dry-run-llm-only",
        action="store_true",
        help="Draft commands with the LLM without connecting to routers (LLM sanity test only)",
    )
    parser.add_argument(
        "--health-check",
        action="store_true",
        help="Run redacted GET /v1/models check against the configured LLM and exit",
    )
    parser.add_argument(
        "--log-dir",
        help="Directory to write redacted run transcript (.txt and .json)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)

    try:
        client = LLMClient.from_env(env_file=args.env_file)
    except LLMClientError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    log = TranscriptLogger(client.redactor)
    log.set_field("model", client.config.model)

    if args.health_check:
        try:
            rc = _run_health_check(client, log)
        except LLMClientError as exc:
            log.emit(f"ERROR: {exc}")
            log.set_field("final_outcome", "HEALTH_ERROR")
            rc = 2
        if args.log_dir:
            log.save(args.log_dir, "health_check")
        return rc

    try:
        ticket_name, ticket_text = _load_ticket(args)
    except (FileNotFoundError, ValueError) as exc:
        log.emit(f"ERROR: {exc}")
        return 2

    log.set_field("ticket_name", ticket_name)
    log.set_field("ticket_text", ticket_text)

    nr = init_nornir(args.inventory)
    hosts_data = get_inventory_context_data(nr)
    valid_hosts = sorted(hosts_data.keys())
    inventory_context = format_inventory_context(hosts_data)

    exit_code = 0
    try:
        log.emit(_banner(f"STEP 1: CHANGE TICKET ({ticket_name})"))
        log.emit(ticket_text)

        # --- Step 2: LLM Draft ---
        log.emit(_banner(f"STEP 2: LLM CONFIG DRAFT ({client.config.model})"))
        draft_messages = build_draft_messages(inventory_context, ticket_text)
        draft_resp = client.chat_completion(draft_messages, temperature=0.1, max_tokens=1024)
        draft = _parse_draft_response(draft_resp["content"], valid_hosts)

        log.add_step(
            "llm_draft_attempt_1",
            {
                "messages": draft_messages,
                "raw_response": draft_resp["content"],
                "latency_seconds": draft_resp["latency_seconds"],
                "usage": draft_resp["usage"],
                "parsed": draft,
            },
        )

        log.emit(f"LLM Latency : {draft_resp['latency_seconds']}s")
        log.emit(f"Summary     : {draft['summary']}")
        log.emit(f"Targets     : {', '.join(draft['target_devices'])}")
        for host_name in draft["target_devices"]:
            log.emit(f"\nProposed commands for {host_name}:")
            for cmd in draft["commands"][host_name]:
                log.emit(f"  {cmd}")
        if draft["notes"]:
            log.emit(f"\nLLM Notes: {draft['notes']}")

        if args.dry_run_llm_only:
            log.set_field("final_outcome", "LLM_DRAFT_ONLY")
            return 0

        # --- Step 3: NAPALM Dry Run (with honest retry on real VyOS syntax error) ---
        attempt = 1
        current_commands = draft["commands"]
        targets = draft["target_devices"]
        dry_run_results: Dict[str, Dict[str, Any]] = {}

        while True:
            log.emit(_banner(f"STEP 3: NAPALM DRY RUN (attempt {attempt}, NO COMMIT)"))
            dry_run_results = dry_run_config(nr, current_commands)
            log.add_step(f"napalm_dry_run_attempt_{attempt}", dry_run_results)

            failed_hosts = [h for h, res in dry_run_results.items() if not res["ok"]]
            if not failed_hosts:
                for host_name in targets:
                    log.emit(f"\nReal NAPALM compare_config() diff for {host_name}:")
                    log.emit(dry_run_results[host_name]["diff"].rstrip())
                break

            for host_name in failed_hosts:
                log.emit(f"\n[DRY-RUN CAUGHT ERROR on {host_name}]")
                log.emit(dry_run_results[host_name]["error"])

            if attempt > args.max_draft_retries:
                log.emit("\nDry run failed after maximum retry attempts. Aborting without commit.")
                log.set_field("final_outcome", "FAILED_DRY_RUN")
                return 1

            # Feed exact VyOS error back to the LLM for each failing host.
            attempt += 1
            log.emit(_banner(f"STEP 3b: FEEDING REAL VYOS ERROR BACK TO LLM (retry {attempt - 1})"))
            for host_name in failed_hosts:
                retry_messages = build_retry_messages(
                    inventory_context=inventory_context,
                    ticket_text=ticket_text,
                    device=host_name,
                    previous_commands=current_commands[host_name],
                    error_output=dry_run_results[host_name]["error"],
                )
                retry_resp = client.chat_completion(retry_messages, temperature=0.1, max_tokens=1024)
                retry_draft = _parse_draft_response(retry_resp["content"], valid_hosts)
                if host_name not in retry_draft["commands"]:
                    raise ValueError(f"LLM retry response omitted commands for {host_name}")
                current_commands[host_name] = retry_draft["commands"][host_name]

                log.add_step(
                    f"llm_draft_retry_{attempt - 1}_{host_name}",
                    {
                        "messages": retry_messages,
                        "raw_response": retry_resp["content"],
                        "latency_seconds": retry_resp["latency_seconds"],
                        "usage": retry_resp["usage"],
                        "parsed": retry_draft,
                    },
                )
                log.emit(f"LLM Retry Latency ({host_name}): {retry_resp['latency_seconds']}s")
                log.emit(f"Corrected commands for {host_name}:")
                for cmd in current_commands[host_name]:
                    log.emit(f"  {cmd}")
                if retry_draft["notes"]:
                    log.emit(f"LLM Fix Notes: {retry_draft['notes']}")

        # --- Step 4: LLM Risk Review of the REAL Diff ---
        log.emit(_banner(f"STEP 4: LLM RISK REVIEW OF REAL DIFF ({client.config.model})"))
        reviews: Dict[str, Dict[str, Any]] = {}
        overall_verdict = "SAFE"

        for host_name in targets:
            device_context = format_inventory_context({host_name: hosts_data[host_name]})
            diff_text = dry_run_results[host_name]["diff"]
            review_messages = build_review_messages(
                device=host_name,
                device_context=device_context,
                ticket_text=ticket_text,
                diff_text=diff_text,
            )
            review_resp = client.chat_completion(review_messages, temperature=0.1, max_tokens=512)
            review = _parse_review_response(review_resp["content"])
            reviews[host_name] = review
            if review["verdict"] == "RISKY":
                overall_verdict = "RISKY"

            log.add_step(
                f"llm_risk_review_{host_name}",
                {
                    "messages": review_messages,
                    "raw_response": review_resp["content"],
                    "latency_seconds": review_resp["latency_seconds"],
                    "usage": review_resp["usage"],
                    "parsed": review,
                },
            )
            log.emit(f"Device            : {host_name}")
            log.emit(f"Review Latency    : {review_resp['latency_seconds']}s")
            log.emit(f"LLM Verdict       : {review['verdict']}")
            log.emit(f"Reason            : {review['reason']}")
            if review["impacted_services"]:
                log.emit(f"Impacted Services : {', '.join(review['impacted_services'])}")

        # --- Step 5: Human Approval Gate ---
        log.emit(_banner("STEP 5: HUMAN APPROVAL GATE"))
        log.emit(f"Overall LLM Risk Verdict: {overall_verdict}")
        approved = _prompt_human_approval(args.auto_decision, log)
        log.add_step(
            "human_approval",
            {
                "approved": approved,
                "auto_decision": args.auto_decision,
                "overall_verdict": overall_verdict,
            },
        )

        if not approved:
            discard_res = discard_candidates(nr, targets)
            log.add_step("discard_on_abort", discard_res)
            log.emit("\nResult: ABORTED (no commit). Candidate configuration discarded; zero router changes applied.")
            log.set_field("final_outcome", "ABORTED_BY_HUMAN")
            return 0

        # --- Step 6: Commit ---
        log.emit(_banner("STEP 6: NAPALM COMMIT"))
        commit_res = commit_config(nr, current_commands)
        log.add_step("napalm_commit", commit_res)

        commit_failures = [h for h, res in commit_res.items() if not res["ok"]]
        if commit_failures:
            for host_name in commit_failures:
                log.emit(f"COMMIT FAILED on {host_name}: {commit_res[host_name]['error']}")
            log.set_field("final_outcome", "COMMIT_FAILED")
            return 1

        for host_name in targets:
            log.emit(f"Committed configuration on {host_name} successfully.")

        # --- Step 7: Nornir Post-Checks ---
        log.emit(_banner("STEP 7: NORNIR NAPALM POST-CHECKS"))
        expected_new_peers = {
            h: extract_added_bgp_neighbors(current_commands[h])
            for h in targets
        }
        post_res = run_post_checks(
            nr=nr,
            targets=targets,
            expected_new_peers_by_host=expected_new_peers,
            bgp_wait_seconds=args.bgp_wait,
        )
        log.add_step("post_checks", post_res)
        log.emit(_format_postcheck_summary(post_res))

        if post_res["all_passed"]:
            log.emit("\nResult: COMMITTED AND VERIFIED (all post-checks passed).")
            log.set_field("final_outcome", "COMMITTED_AND_VERIFIED")
            return 0

        # --- Step 8: Automatic Rollback on Post-Check Failure ---
        log.emit(_banner("STEP 8: POST-CHECK FAILED -> AUTOMATIC NAPALM ROLLBACK"))
        log.emit("Detected post-check failures:")
        for fail in post_res["failures"]:
            log.emit(f"  - {fail}")

        failed_targets = [h for h, hdata in post_res["hosts"].items() if not hdata["passed"]]
        rb_res = rollback_devices(nr, failed_targets)
        log.add_step("napalm_rollback", rb_res)

        rb_errors = [h for h, res in rb_res.items() if not res["ok"]]
        if rb_errors:
            for host_name in rb_errors:
                log.emit(f"ROLLBACK FAILED on {host_name}: {rb_res[host_name]['error']}")
            log.set_field("final_outcome", "ROLLBACK_FAILED")
            return 1

        for host_name in failed_targets:
            log.emit(f"NAPALM rollback() completed on {host_name}.")

        log.emit(_banner("STEP 8b: POST-ROLLBACK VERIFICATION"))
        post_rb_res = run_post_checks(
            nr=nr,
            targets=failed_targets,
            expected_new_peers_by_host={},
            forbidden_peers_by_host={h: expected_new_peers.get(h, []) for h in failed_targets},
            bgp_wait_seconds=15,
        )
        log.add_step("post_rollback_checks", post_rb_res)
        log.emit(_format_postcheck_summary(post_rb_res))

        if post_rb_res["all_passed"]:
            log.emit("\nResult: AUTOMATIC ROLLBACK SUCCEEDED (device cleanly restored to healthy baseline).")
            log.set_field("final_outcome", "ROLLED_BACK_AFTER_POSTCHECK_FAILURE")
            return 0

        log.emit("\nResult: ROLLBACK EXECUTED BUT POST-ROLLBACK CHECKS STILL FAILED.")
        log.set_field("final_outcome", "ROLLBACK_VERIFICATION_FAILED")
        return 1

    except (LLMClientError, ValueError, KeyError) as exc:
        log.emit(f"\nERROR: {exc}")
        log.set_field("final_outcome", "ERROR")
        exit_code = 1
    finally:
        try:
            nr.close_connections()
        except Exception:  # noqa: BLE001
            pass
        if args.log_dir:
            txt_path, json_path = log.save(args.log_dir, ticket_name)
            print(f"\nSaved redacted transcript: {txt_path}", flush=True)
            print(f"Saved redacted JSON log  : {json_path}", flush=True)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
