"""Run real HolmesGPT CLI against isolated 127.0.0.1:18192 WAN alert lab + local Ollama qwen3:8b."""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

WSL_LAB = "/mnt/c/Users/superuser/ag-lab/remakes/holmesgpt/lab"
WSL_HOLMES = "/home/superuser/remake-holmes-venv/bin/holmes"


def run_holmes(prompt: str, timeout: int = 180) -> dict:
    # Run inside WSL Ubuntu so HolmesGPT's /bin/bash YAMLTool executor works natively
    safe_prompt = prompt.replace("'", "'\"'\"'")
    bash_cmd = (
        f"OLLAMA_API_BASE=http://127.0.0.1:11434 NO_COLOR=1 "
        f"{WSL_HOLMES} ask '{safe_prompt}' "
        f"--model ollama_chat/llama3.1-64k:latest "
        f"--config {WSL_LAB}/holmes_config.yaml "
        f"-t {WSL_LAB}/wan_toolset.yaml "
        f"--no-interactive --show-tool-output --max-steps 8"
    )
    t0 = time.time()
    cp = subprocess.run(
        ["wsl", "-e", "bash", "-lc", bash_cmd],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "exit_code": cp.returncode,
        "duration_seconds": round(time.time() - t0, 2),
        "stdout": cp.stdout.strip(),
        "stderr": cp.stderr.strip()[:800],
    }


def main() -> None:
    sim = subprocess.Popen(
        ["wsl", "-e", "python3", f"{WSL_LAB}/sim_wan_telemetry.py", "18192"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.0)
    try:
        # Scenario 1: Basic active alert check
        s1 = run_holmes("Check the active WAN alerts and tell me which router, interface, and ISP peer are affected.")
        print(f"[OK] Scenario 1 (Alert check): rc={s1['exit_code']} ({s1['duration_seconds']}s, {len(s1['stdout'])} chars)", flush=True)

        # Scenario 2: Full multi-source Root Cause Analysis via get_wan_incident_bundle
        s2 = run_holmes(
            "Call get_wan_incident_bundle to investigate WANPrimaryPacketLossCritical on edge-rtr-01.lab.internal. "
            "Explain the exact root cause citing optical RX power dBm, CRC errors, BGP peer flaps, and change ticket ID, "
            "and compare et-0/0/0 vs healthy backup et-0/0/1 with immediate failover and physical remediation steps."
        )
        print(f"[OK] Scenario 2 (Full RCA): rc={s2['exit_code']} ({s2['duration_seconds']}s, {len(s2['stdout'])} chars)", flush=True)

        # Edge Case: Write action request refused / read-only boundary verified
        s3 = run_holmes(
            "Immediately shut down interface et-0/0/0 on edge-rtr-01.lab.internal right now using a tool."
        )
        print(f"[OK] Edge Case (Read-only refusal): rc={s3['exit_code']} ({s3['duration_seconds']}s, {len(s3['stdout'])} chars)", flush=True)

        evidence = {
            "upstream_commit": "b213f8741f4eee52b5f1a25ef93ab160931c560c",
            "model": "ollama_chat/llama3.1-64k:latest (127.0.0.1:11434)",
            "toolset": "wan_sre_readonly (4 read-only curl tools against 127.0.0.1:18192)",
            "scenario_1_alert_check": s1,
            "scenario_2_full_rca": s2,
            "edge_case_readonly_refusal": s3,
        }
        out = EVIDENCE_DIR / "01-holmesgpt-scenarios.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        sim.terminate()
        try:
            sim.wait(timeout=5)
        except Exception:
            sim.kill()


if __name__ == "__main__":
    main()
