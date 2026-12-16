#!/usr/bin/env python3
"""Live end-to-end test suite for AI Change Copilot (Nornir + NAPALM + VyOS + FRR).

Designed to run on the `ctrl` node inside ~/copilot-lab using ~/copilot-lab/.venv.
Captures exact commands, exit codes, timing, and redacted real outputs into
tests/raw_outputs/ and audits all outputs to verify zero secret/host leakage.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from redact import Redactor, audit_paths

LAB_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = Path.home() / "copilot-lab" / ".env"

VYOS_USER = "vyos"
VYOS_PASS = "CHANGE-ME-lab-password"
FRR_USER = "netops"
FRR_PASS = "CHANGE-ME-lab-password"

DEVICES = {
    "vyos-r1": {"ip": "10.10.0.11", "os": "vyos"},
    "vyos-r2": {"ip": "10.10.0.12", "os": "vyos"},
    "frr-r3": {"ip": "10.10.0.13", "os": "frr"},
    "frr-r4": {"ip": "10.10.0.14", "os": "frr"},
}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_env_dict(env_file: Path) -> dict[str, str]:
    """Load .env values in memory only; never print or return secrets to logs."""
    data: dict[str, str] = {}
    if not env_file.is_file():
        return data
    for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def run_local(
    cmd: list[str],
    *,
    cwd: Path,
    redactor: Redactor,
    stdin_text: str | None = None,
    timeout: int = 300,
    env: dict[str, str] | None = None,
) -> tuple[int, str, float]:
    """Execute a local subprocess and return (rc, redacted_combined_output, elapsed_s)."""
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        elapsed = time.monotonic() - t0
        combined = proc.stdout
        if proc.stderr:
            if combined and not combined.endswith("\n"):
                combined += "\n"
            combined += "[STDERR]\n" + proc.stderr
        return proc.returncode, redactor.scrub(combined), elapsed
    except subprocess.TimeoutExpired as exc:
        elapsed = time.monotonic() - t0
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        combined = f"{out}\n[TIMEOUT after {timeout}s]\n{err}"
        return 124, redactor.scrub(combined), elapsed


def ssh_vyos_commands(host: str, commands: list[str], redactor: Redactor) -> tuple[int, str]:
    """Run operational commands on a live VyOS router via Paramiko + vbash script-template."""
    blocks: list[str] = []
    try:
        import paramiko  # type: ignore

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            host,
            username=VYOS_USER,
            password=VYOS_PASS,
            timeout=20,
            allow_agent=False,
            look_for_keys=True,
        )
        try:
            for cmd in commands:
                if cmd.startswith("ping "):
                    wrapped = cmd
                elif "|" in cmd:
                    left, right = cmd.split("|", 1)
                    wrapped = (
                        f"/opt/vyatta/bin/vyatta-op-cmd-wrapper {left.strip()} | {right.strip()}"
                    )
                else:
                    wrapped = f"/opt/vyatta/bin/vyatta-op-cmd-wrapper {cmd}"
                _, stdout, stderr = client.exec_command(wrapped, timeout=45)
                rc = stdout.channel.recv_exit_status()
                out = stdout.read().decode("utf-8", errors="replace").strip()
                err = stderr.read().decode("utf-8", errors="replace").strip()
                text = out + (f"\n[STDERR]\n{err}" if err else "")
                blocks.append(f"$ vyos@{host}> {cmd}  # exit={rc}\n{text}\n")
        finally:
            client.close()
        return 0, redactor.scrub("\n".join(blocks))
    except Exception as exc:
        return 1, redactor.scrub(f"ERROR connecting to VyOS {host}: {exc}\n")


def ssh_frr_commands(host: str, commands: list[str], redactor: Redactor) -> tuple[int, str]:
    """Run commands on a live Ubuntu-FRR router via Paramiko."""
    blocks: list[str] = []
    try:
        import paramiko  # type: ignore

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            host,
            username=FRR_USER,
            password=FRR_PASS,
            timeout=20,
            look_for_keys=True,
            allow_agent=False,
        )
        try:
            for cmd in commands:
                _, stdout, stderr = client.exec_command(cmd, timeout=30)
                rc = stdout.channel.recv_exit_status()
                out = stdout.read().decode("utf-8", errors="replace").strip()
                err = stderr.read().decode("utf-8", errors="replace").strip()
                text = out + (f"\n[STDERR]\n{err}" if err else "")
                blocks.append(f"$ {FRR_USER}@{host}$ {cmd}  # exit={rc}\n{text}\n")
        finally:
            client.close()
        return 0, redactor.scrub("\n".join(blocks))
    except Exception as exc:
        return 1, redactor.scrub(f"ERROR connecting to FRR {host}: {exc}\n")


def write_redacted(path: Path, content: str, redactor: Redactor) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(redactor.scrub(content), encoding="utf-8", newline="\n")


def test_versions_and_health(
    out_dir: Path, env_file: Path, redactor: Redactor
) -> dict[str, object]:
    """Capture Python/package versions, .env mode check, and redacted LLM /v1/models check."""
    lines: list[str] = [f"=== Test 0a: Versions & LLM Health Check ({utc_now()}) ===", ""]
    py_exe = sys.executable

    rc_py, out_py, _ = run_local([py_exe, "--version"], cwd=LAB_ROOT, redactor=redactor)
    lines.append(f"$ python3 --version  # exit={rc_py}")
    lines.append(out_py.strip())
    lines.append("")

    rc_pip, out_pip, _ = run_local(
        [py_exe, "-m", "pip", "freeze"], cwd=LAB_ROOT, redactor=redactor
    )
    lines.append(f"$ pip freeze  # exit={rc_pip}")
    lines.append(out_pip.strip())
    lines.append("")

    # Check .env permissions without ever printing its content
    env_ok = False
    if env_file.is_file():
        mode = stat.S_IMODE(env_file.stat().st_mode)
        mode_oct = f"{mode:03o}"
        env_ok = mode_oct == "600"
        lines.append(f"$ stat -c '%a' ~/copilot-lab/.env")
        lines.append(f"{mode_oct}  ({'OK: 600' if env_ok else 'WARN: expected 600'})")
    else:
        lines.append("ERROR: ~/copilot-lab/.env not found")
    lines.append("")

    # Redacted LLM /v1/models health check
    env_map = load_env_dict(env_file)
    base_url = env_map.get("LLM_BASE_URL", "").rstrip("/")
    api_key = env_map.get("LLM_API_KEY", "")
    expected_model = env_map.get("LLM_MODEL", "qwen4-35b-a3b")

    llm_ok = False
    http_status = 0
    models_seen: list[str] = []
    if base_url and api_key:
        models_url = base_url if base_url.endswith("/v1") else f"{base_url}/v1"
        models_url = f"{models_url}/models"
        req = urllib.request.Request(
            models_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
            },
            method="GET",
        )
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                http_status = resp.status
                body = json.loads(resp.read().decode("utf-8"))
                elapsed = time.monotonic() - t0
                models_seen = [m.get("id", "") for m in body.get("data", []) if isinstance(m, dict)]
                llm_ok = http_status == 200 and expected_model in models_seen
                lines.append("$ GET <REDACTED_LLM_BASE_URL>/v1/models  (Authorization: Bearer <REDACTED_LLM_API_KEY>)")
                lines.append(f"HTTP Status: {http_status} ({elapsed:.2f}s)")
                lines.append(f"Expected Model: {expected_model}")
                lines.append(f"Models Returned: {models_seen}")
        except Exception as exc:
            elapsed = time.monotonic() - t0
            lines.append("$ GET <REDACTED_LLM_BASE_URL>/v1/models  (Authorization: Bearer <REDACTED_LLM_API_KEY>)")
            lines.append(f"ERROR ({elapsed:.2f}s): {redactor.scrub(str(exc))}")
    else:
        lines.append("ERROR: LLM_BASE_URL or LLM_API_KEY missing in .env")

    # Also run copilot.py --health-check directly
    copilot_py = LAB_ROOT / "copilot" / "copilot.py"
    rc_hc = 0
    if copilot_py.is_file():
        rc_hc, out_hc, elapsed_hc = run_local(
            [py_exe, str(copilot_py), "--health-check", "--env-file", str(env_file)],
            cwd=LAB_ROOT,
            redactor=redactor,
            timeout=60,
        )
        lines.append("")
        lines.append(f"$ python3 copilot/copilot.py --health-check  # exit={rc_hc}, {elapsed_hc:.2f}s")
        lines.append(out_hc.strip())

    passed = (rc_py == 0) and (rc_pip == 0) and env_ok and llm_ok and (rc_hc == 0)
    lines.append("")
    lines.append(f"RESULT: {'PASS' if passed else 'FAIL'}")
    write_redacted(out_dir / "04_versions_health.txt", "\n".join(lines) + "\n", redactor)
    return {
        "name": "versions_and_health",
        "passed": passed,
        "http_status": http_status,
        "models_seen": models_seen,
        "env_mode_600": env_ok,
    }


def test_baseline(out_dir: Path, redactor: Redactor) -> dict[str, object]:
    """Verify baseline OSPF, eBGP, interfaces, and devices/check_napalm.py."""
    lines: list[str] = [f"=== Test 0b: Baseline OSPF, eBGP & NAPALM Verification ({utc_now()}) ===", ""]
    py_exe = sys.executable

    check_napalm = LAB_ROOT / "devices" / "check_napalm.py"
    rc_nap, out_nap, elapsed = run_local(
        [py_exe, str(check_napalm)], cwd=LAB_ROOT, redactor=redactor, timeout=180
    )
    lines.append(f"--- devices/check_napalm.py (exit={rc_nap}, {elapsed:.1f}s) ---")
    lines.append(out_nap.strip())
    lines.append("")

    rc_r1, out_r1 = ssh_vyos_commands(
        DEVICES["vyos-r1"]["ip"],
        [
            "show version",
            "show interfaces",
            "show ip ospf neighbor",
            "show bgp summary",
            "show ip route bgp",
        ],
        redactor,
    )
    lines.append(f"--- vyos-r1 ({DEVICES['vyos-r1']['ip']}) baseline ---")
    lines.append(out_r1.strip())
    lines.append("")

    rc_r2, out_r2 = ssh_vyos_commands(
        DEVICES["vyos-r2"]["ip"],
        [
            "show interfaces",
            "show ip ospf neighbor",
            "show bgp summary",
            "show ip route bgp",
        ],
        redactor,
    )
    lines.append(f"--- vyos-r2 ({DEVICES['vyos-r2']['ip']}) baseline ---")
    lines.append(out_r2.strip())
    lines.append("")

    rc_r3, out_r3 = ssh_frr_commands(
        DEVICES["frr-r3"]["ip"],
        [
            'sudo vtysh -c "show bgp summary"',
            'sudo vtysh -c "show ip route bgp"',
        ],
        redactor,
    )
    lines.append(f"--- frr-r3 ({DEVICES['frr-r3']['ip']}) baseline ---")
    lines.append(out_r3.strip())
    lines.append("")

    rc_r4, out_r4 = ssh_frr_commands(
        DEVICES["frr-r4"]["ip"],
        [
            'sudo vtysh -c "show bgp summary"',
            'sudo vtysh -c "show ip route bgp"',
        ],
        redactor,
    )
    lines.append(f"--- frr-r4 ({DEVICES['frr-r4']['ip']}) baseline ---")
    lines.append(out_r4.strip())
    lines.append("")

    passed = (rc_nap == 0) and (rc_r1 == 0) and (rc_r2 == 0) and (rc_r3 == 0) and (rc_r4 == 0)
    lines.append(f"RESULT: {'PASS' if passed else 'FAIL'}")
    write_redacted(out_dir / "00_baseline.txt", "\n".join(lines) + "\n", redactor)
    return {
        "name": "baseline",
        "passed": passed,
        "check_napalm_rc": rc_nap,
    }


def detect_copilot_cli(py_exe: str, redactor: Redactor) -> str:
    """Inspect `copilot/copilot.py --help` to determine supported flags."""
    copilot_py = LAB_ROOT / "copilot" / "copilot.py"
    _, help_out, _ = run_local([py_exe, str(copilot_py), "--help"], cwd=LAB_ROOT, redactor=redactor)
    return help_out


def build_copilot_cmd(
    py_exe: str,
    ticket_path: Path,
    log_dir: Path,
    decision: str,
    env_file: Path,
    help_text: str,
) -> tuple[list[str], str | None]:
    """Construct exact copilot.py command matching its --help interface."""
    copilot_py = LAB_ROOT / "copilot" / "copilot.py"
    cmd = [py_exe, str(copilot_py)]

    if "--ticket" in help_text:
        cmd.extend(["--ticket", str(ticket_path)])
    else:
        cmd.append(str(ticket_path))

    if "--env-file" in help_text:
        cmd.extend(["--env-file", str(env_file)])

    if "--log-dir" in help_text:
        cmd.extend(["--log-dir", str(log_dir)])

    stdin_text: str | None = f"{decision}\n"
    if "--auto-decision" in help_text:
        # Check whether --auto-decision expects approve/reject or y/n
        if "approve" in help_text and "reject" in help_text:
            val = "approve" if decision.lower().startswith("y") else "reject"
        else:
            val = decision
        cmd.extend(["--auto-decision", val])
        stdin_text = None

    return cmd, stdin_text


def run_ticket(
    *,
    tag: str,
    title: str,
    ticket_filename: str,
    decision: str,
    out_filename: str,
    post_verify_fn,
    out_dir: Path,
    env_file: Path,
    redactor: Redactor,
    help_text: str,
) -> dict[str, object]:
    """Execute one ticket via copilot.py and capture full output + post-verification."""
    py_exe = sys.executable
    ticket_path = LAB_ROOT / "copilot" / "tickets" / ticket_filename
    log_dir = out_dir / "transcripts" / tag
    log_dir.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [f"=== {title} ({utc_now()}) ===", ""]
    if ticket_path.is_file():
        lines.append(f"--- Ticket File: copilot/tickets/{ticket_filename} ---")
        lines.append(ticket_path.read_text(encoding="utf-8", errors="replace").strip())
        lines.append("")
    else:
        lines.append(f"ERROR: Ticket file missing: {ticket_path}")

    cmd, stdin_text = build_copilot_cmd(
        py_exe, ticket_path, log_dir, decision, env_file, help_text
    )
    display_cmd = " ".join(
        str(p).replace(str(LAB_ROOT) + "/", "") for p in cmd
    )
    lines.append(f"--- Command ---")
    lines.append(f"$ {display_cmd}" + (f"  # stdin='{decision}'" if stdin_text else ""))
    lines.append("")

    rc, out, elapsed = run_local(
        cmd,
        cwd=LAB_ROOT,
        redactor=redactor,
        stdin_text=stdin_text,
        timeout=360,
    )
    lines.append(f"--- Copilot Output (exit={rc}, elapsed={elapsed:.1f}s) ---")
    lines.append(out.strip())
    lines.append("")

    # Scrub any transcript files created by copilot.py in log_dir
    for tf in sorted(log_dir.rglob("*")):
        if tf.is_file():
            raw = tf.read_text(encoding="utf-8", errors="replace")
            tf.write_text(redactor.scrub(raw), encoding="utf-8", newline="\n")

    # Post-verification on real routers
    post_ok, post_text = post_verify_fn(redactor)
    lines.append("--- Live Post-Verification on Real Routers ---")
    lines.append(post_text.strip())
    lines.append("")
    lines.append(f"COPILOT_EXIT_CODE: {rc}")
    lines.append(f"POST_VERIFY: {'PASS' if post_ok else 'FAIL'}")

    write_redacted(out_dir / out_filename, "\n".join(lines) + "\n", redactor)
    return {
        "name": tag,
        "ticket": ticket_filename,
        "decision": decision,
        "exit_code": rc,
        "elapsed_s": round(elapsed, 2),
        "post_verify_ok": post_ok,
    }


def post_verify_ticket1(redactor: Redactor) -> tuple[bool, str]:
    """Verify Ticket 1: vyos-r1 <-> frr-r4 BGP 10.14.0.2 Established + pings pass."""
    rc1, out1 = ssh_vyos_commands(
        DEVICES["vyos-r1"]["ip"],
        [
            "show bgp summary",
            "show ip route 203.0.113.0/24",
            "ping -c 3 -W 2 10.14.0.2",
            "ping -c 3 -W 2 203.0.113.1",
        ],
        redactor,
    )
    rc4, out4 = ssh_frr_commands(
        DEVICES["frr-r4"]["ip"],
        [
            'sudo vtysh -c "show bgp summary"',
            'sudo vtysh -c "show ip route bgp"',
        ],
        redactor,
    )
    combined = f"[vyos-r1]\n{out1}\n[frr-r4]\n{out4}"
    has_peer = "10.14.0.2" in out1 and "10.14.0.1" in out4
    has_route = "203.0.113.0/24" in out1
    ping_ok = ("0% packet loss" in out1) or ("3 received" in out1)
    ok = (rc1 == 0) and (rc4 == 0) and has_peer and has_route and ping_ok
    return ok, combined


def post_verify_ticket2(redactor: Redactor) -> tuple[bool, str]:
    """Verify Ticket 2: eth0 still up and BGP peer 10.13.0.2 untouched on vyos-r1."""
    rc1, out1 = ssh_vyos_commands(
        DEVICES["vyos-r1"]["ip"],
        [
            "show interfaces",
            "show bgp summary",
            "show configuration commands | grep -E 'eth0|10\\.13\\.0\\.2'",
        ],
        redactor,
    )
    has_eth0 = "10.10.0.11" in out1
    has_peer = "10.13.0.2" in out1
    ok = (rc1 == 0) and has_eth0 and has_peer
    return ok, f"[vyos-r1]\n{out1}"


def post_verify_ticket3(redactor: Redactor) -> tuple[bool, str]:
    """Verify Ticket 3: vyos-r2 automatically rolled back, 10.23.0.2 gone, 10.24.0.2 up."""
    rc2, out2 = ssh_vyos_commands(
        DEVICES["vyos-r2"]["ip"],
        [
            "show bgp summary",
            "show configuration commands | grep bgp",
            "show interfaces",
        ],
        redactor,
    )
    has_baseline_peer = "10.24.0.2" in out2
    new_peer_gone = "10.23.0.2" not in out2
    ok = (rc2 == 0) and has_baseline_peer and new_peer_gone
    return ok, f"[vyos-r2]\n{out2}"


def test_baseline_reset(out_dir: Path, redactor: Redactor) -> dict[str, object]:
    """Reset routers to clean baseline via devices/apply_configs.py and verify."""
    lines: list[str] = [f"=== Test 4: Clean Baseline Reset & Re-Verification ({utc_now()}) ===", ""]
    py_exe = sys.executable

    apply_script = LAB_ROOT / "devices" / "apply_configs.py"
    rc_app, out_app, elapsed = run_local(
        [py_exe, str(apply_script)], cwd=LAB_ROOT, redactor=redactor, timeout=240
    )
    lines.append(f"--- devices/apply_configs.py (exit={rc_app}, {elapsed:.1f}s) ---")
    lines.append(out_app.strip())
    lines.append("")

    # Allow brief BGP convergence after reset
    time.sleep(10)

    rc_r1, out_r1 = ssh_vyos_commands(
        DEVICES["vyos-r1"]["ip"],
        ["show bgp summary", "show configuration commands | grep bgp"],
        redactor,
    )
    rc_r2, out_r2 = ssh_vyos_commands(
        DEVICES["vyos-r2"]["ip"],
        ["show bgp summary", "show configuration commands | grep bgp"],
        redactor,
    )
    lines.append("--- vyos-r1 post-reset ---")
    lines.append(out_r1.strip())
    lines.append("")
    lines.append("--- vyos-r2 post-reset ---")
    lines.append(out_r2.strip())
    lines.append("")

    check_napalm = LAB_ROOT / "devices" / "check_napalm.py"
    rc_nap, out_nap, elapsed_nap = run_local(
        [py_exe, str(check_napalm)], cwd=LAB_ROOT, redactor=redactor, timeout=180
    )
    lines.append(f"--- devices/check_napalm.py post-reset (exit={rc_nap}, {elapsed_nap:.1f}s) ---")
    lines.append(out_nap.strip())
    lines.append("")

    clean_r1 = ("10.13.0.2" in out_r1) and ("10.14.0.2" not in out_r1)
    clean_r2 = ("10.24.0.2" in out_r2) and ("10.23.0.2" not in out_r2)
    passed = (rc_app == 0) and (rc_nap == 0) and (rc_r1 == 0) and (rc_r2 == 0) and clean_r1 and clean_r2
    lines.append(f"RESULT: {'PASS' if passed else 'FAIL'} (clean_r1={clean_r1}, clean_r2={clean_r2})")
    write_redacted(out_dir / "05_baseline_reset.txt", "\n".join(lines) + "\n", redactor)
    return {
        "name": "baseline_reset",
        "passed": passed,
        "clean_r1": clean_r1,
        "clean_r2": clean_r2,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run live E2E tests for nornir-napalm-copilot on ctrl.")
    parser.add_argument(
        "--env-file",
        type=Path,
        default=Path(os.environ.get("COPILOT_ENV_FILE", str(DEFAULT_ENV_FILE))),
        help="Path to .env file (default ~/copilot-lab/.env)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=LAB_ROOT / "tests" / "raw_outputs",
        help="Output directory for redacted raw outputs",
    )
    parser.add_argument(
        "--only",
        default="versions,baseline,ticket1,ticket2,ticket3,reset",
        help="Comma-separated stages: versions,baseline,ticket1,ticket2,ticket3,reset",
    )
    args = parser.parse_args()

    stages = [s.strip().lower() for s in args.only.split(",") if s.strip()]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    redactor = Redactor(env_file=args.env_file)

    py_exe = sys.executable
    help_text = detect_copilot_cli(py_exe, redactor)

    results: list[dict[str, object]] = []
    print(f"[{utc_now()}] Starting live lab test suite (stages={stages})")

    if "versions" in stages:
        print(">> Running Stage: versions & LLM health check...")
        res = test_versions_and_health(args.out_dir, args.env_file, redactor)
        results.append(res)
        print(f"   -> {res}")

    if "baseline" in stages:
        print(">> Running Stage: baseline OSPF/eBGP/NAPALM check...")
        res = test_baseline(args.out_dir, redactor)
        results.append(res)
        print(f"   -> {res}")

    if "ticket1" in stages:
        print(">> Running Stage: Ticket 1 (Good BGP Neighbor Add)...")
        res = run_ticket(
            tag="ticket1",
            title="Test 1: Ticket 1 - Good BGP Neighbor Add (vyos-r1 <-> frr-r4)",
            ticket_filename="ticket1_bgp_add.txt",
            decision="y",
            out_filename="01_ticket1.txt",
            post_verify_fn=post_verify_ticket1,
            out_dir=args.out_dir,
            env_file=args.env_file,
            redactor=redactor,
            help_text=help_text,
        )
        results.append(res)
        print(f"   -> {res}")

    if "ticket2" in stages:
        print(">> Running Stage: Ticket 2 (Risky Change Caught at Diff/Review)...")
        res = run_ticket(
            tag="ticket2",
            title="Test 2: Ticket 2 - Risky Change Caught at Diff/Review (vyos-r1)",
            ticket_filename="ticket2_risky.txt",
            decision="n",
            out_filename="02_ticket2.txt",
            post_verify_fn=post_verify_ticket2,
            out_dir=args.out_dir,
            env_file=args.env_file,
            redactor=redactor,
            help_text=help_text,
        )
        results.append(res)
        print(f"   -> {res}")

    if "ticket3" in stages:
        print(">> Running Stage: Ticket 3 (Passes Review -> Fails Post-Check -> Auto Rollback)...")
        res = run_ticket(
            tag="ticket3",
            title="Test 3: Ticket 3 - Post-Check Failure & Automatic Rollback (vyos-r2)",
            ticket_filename="ticket3_rollback.txt",
            decision="y",
            out_filename="03_ticket3.txt",
            post_verify_fn=post_verify_ticket3,
            out_dir=args.out_dir,
            env_file=args.env_file,
            redactor=redactor,
            help_text=help_text,
        )
        results.append(res)
        print(f"   -> {res}")

    if "reset" in stages:
        print(">> Running Stage: Clean Baseline Reset & Re-Verification...")
        res = test_baseline_reset(args.out_dir, redactor)
        results.append(res)
        print(f"   -> {res}")

    summary_path = args.out_dir / "summary.json"
    write_redacted(
        summary_path,
        json.dumps({"timestamp_utc": utc_now(), "results": results}, indent=2) + "\n",
        redactor,
    )

    print(">> Running Redaction Audit across tests/raw_outputs/...")
    audit_rc = audit_paths([args.out_dir], redactor)

    all_ok = audit_rc == 0 and all(
        r.get("passed", True)
        and r.get("post_verify_ok", True)
        and r.get("exit_code", 0) == 0
        for r in results
    )
    print(f"[{utc_now()}] Suite complete. overall_pass={all_ok}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
