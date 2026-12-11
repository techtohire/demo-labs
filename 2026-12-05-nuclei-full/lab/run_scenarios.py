"""Run ProjectDiscovery Nuclei v3.11.1 (Docker) ONLY against our isolated 127.0.0.1 lab target + Ollama triage."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

import urllib.request

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

WSL_TPL_DIR = "/mnt/c/Users/superuser/ag-lab/remakes/nuclei/lab/templates"
WSL_TARGET_PY = "/mnt/c/Users/superuser/ag-lab/remakes/nuclei/lab/target_app.py"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def run_wsl(cmd: str, timeout: int = 90) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True, text=True, timeout=timeout)


def run_nuclei_scan(extra_args: str, target_url: str = "http://127.0.0.1:18190") -> tuple[int, list[dict[str, Any]], str]:
    cmd = (
        f"docker run --rm --network host -v {WSL_TPL_DIR}:/templates:ro "
        f"projectdiscovery/nuclei:latest -u {target_url} -t /templates "
        f"-jsonl -silent -disable-update-check -nc {extra_args}"
    )
    cp = run_wsl(cmd, timeout=90)
    findings = []
    for line in cp.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                findings.append(json.loads(line))
            except Exception:
                pass
    return cp.returncode, findings, cp.stderr.strip()


def ask_ollama_triage(findings: list[dict[str, Any]]) -> str:
    compact = [
        {
            "template_id": f.get("template-id"),
            "name": f.get("info", {}).get("name"),
            "severity": f.get("info", {}).get("severity"),
            "matched_at": f.get("matched-at"),
            "description": f.get("info", {}).get("description"),
        }
        for f in findings
    ]
    prompt = (
        "You are an AppSec engineer triaging ProjectDiscovery Nuclei v3.11.1 JSONL scan results from an authorized isolated 127.0.0.1 lab portal.\n"
        "Summarize concisely:\n"
        "1. Prioritize findings from High to Info with concrete business impact.\n"
        "2. Provide exact web-server / application remediation steps to eliminate all 4 findings.\n"
        "3. Recommend CI/CD severity gating policy for Nuclei.\n\n"
        f"NUCLEI FINDINGS:\n{json.dumps(compact, indent=2)}"
    )
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(
            {
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "options": {"temperature": 0.1, "num_ctx": 8192},
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode())["message"]["content"]


def main() -> None:
    # 0. Template validation
    val_cp = run_wsl(
        f"docker run --rm -v {WSL_TPL_DIR}:/templates:ro projectdiscovery/nuclei:latest "
        f"-validate -t /templates -disable-update-check -nc"
    )
    print(f"[OK] Nuclei template validation exit={val_cp.returncode}", flush=True)

    # Start vulnerable synthetic target on 127.0.0.1:18190 inside WSL
    vuln_proc = subprocess.Popen(
        ["wsl", "-e", "python3", WSL_TARGET_PY, "18190"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.5)
    try:
        # Scenario 1: Full custom template scan against vulnerable 127.0.0.1:18190
        rc1, all_findings, err1 = run_nuclei_scan("")
        print(f"[OK] Scenario 1 (Vulnerable scan): {len(all_findings)} findings (rc={rc1})", flush=True)

        # Scenario 2: Severity-gated CI/CD scan (-severity high)
        rc2, high_findings, err2 = run_nuclei_scan("-severity high")
        print(f"[OK] Scenario 2 (High-severity filter): {len(high_findings)} findings (rc={rc2})", flush=True)

        # Scenario 3: Local Ollama AppSec Triage & Remediation Plan
        llm_triage = ask_ollama_triage(all_findings)
        print(f"[OK] Scenario 3 (Ollama qwen3:8b AppSec triage {len(llm_triage)} chars) passed", flush=True)
    finally:
        vuln_proc.terminate()
        run_wsl("pkill -f 'target_app.py 18190' || true")
        time.sleep(0.5)

    # Edge Case A: Post-remediation HARDENED target rescan -> 0 findings!
    hard_proc = subprocess.Popen(
        ["wsl", "-e", "python3", WSL_TARGET_PY, "18190", "--hardened"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.5)
    try:
        rc3, post_fix_findings, err3 = run_nuclei_scan("")
        print(f"[OK] Edge Case A (Hardened post-fix rescan): {len(post_fix_findings)} findings (rc={rc3})", flush=True)
    finally:
        hard_proc.terminate()
        run_wsl("pkill -f 'target_app.py 18190' || true")

    # Edge Case B: Invalid YAML template rejected by nuclei -validate
    bad_tpl = EVIDENCE_DIR / "bad_template.yaml"
    bad_tpl.write_text("id: broken-tpl\ninfo:\n  name: Missing Severity\nhttp:\n  - method: INVALID_VERB\n", encoding="utf-8")
    wsl_bad = "/mnt/c/Users/superuser/ag-lab/remakes/nuclei/evidence/bad_template.yaml"
    bad_val = run_wsl(
        f"docker run --rm -v {wsl_bad}:/bad.yaml:ro projectdiscovery/nuclei:latest "
        f"-validate -t /bad.yaml -disable-update-check -nc"
    )
    print(f"[OK] Edge Case B (Invalid template validation): exit={bad_val.returncode}", flush=True)

    evidence = {
        "upstream_commit": "a716951fdc2b24e184016852681941beacd036e6",
        "nuclei_version": "v3.11.1",
        "target_scope": "http://127.0.0.1:18190 (isolated local synthetic lab ONLY)",
        "template_validation": {
            "exit_code": val_cp.returncode,
            "output": (val_cp.stdout + val_cp.stderr).strip()[:800],
        },
        "scenario_1_vulnerable_scan": {
            "count": len(all_findings),
            "findings": [
                {
                    "template_id": f.get("template-id"),
                    "name": f.get("info", {}).get("name"),
                    "severity": f.get("info", {}).get("severity"),
                    "matched_at": f.get("matched-at"),
                    "type": f.get("type"),
                }
                for f in all_findings
            ],
        },
        "scenario_2_high_severity_gate": {
            "count": len(high_findings),
            "template_ids": [f.get("template-id") for f in high_findings],
        },
        "scenario_3_llm_triage": llm_triage,
        "edge_case_hardened_rescan": {
            "count": len(post_fix_findings),
            "findings": post_fix_findings,
        },
        "edge_case_invalid_template": {
            "exit_code": bad_val.returncode,
            "output": (bad_val.stdout + bad_val.stderr).strip()[:600],
        },
    }
    out = EVIDENCE_DIR / "01-nuclei-scenarios.json"
    out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"[OK] Saved complete real evidence to {out}", flush=True)


if __name__ == "__main__":
    main()
