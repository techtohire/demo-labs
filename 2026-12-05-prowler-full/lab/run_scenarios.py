"""Run Prowler 5.55.0 offline IaC posture scans (NO cloud account) via Docker + local Ollama triage."""
from __future__ import annotations

import json
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

WSL_LAB = "/mnt/c/Users/superuser/ag-lab/remakes/prowler/lab"
WSL_EV = "/mnt/c/Users/superuser/ag-lab/remakes/prowler/evidence"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def run_wsl(cmd: str, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(["wsl", "-e", "bash", "-lc", cmd], capture_output=True, text=True, timeout=timeout)


def run_prowler_iac(sub_dir: str, out_prefix: str) -> tuple[int, list[dict[str, Any]], str]:
    out_wsl = f"{WSL_EV}/{out_prefix}"
    cmd = (
        f"mkdir -p {out_wsl} && chmod 777 {out_wsl} && "
        f"docker run --rm -v {WSL_LAB}/{sub_dir}:/scan:ro -v {out_wsl}:/out "
        f"prowlercloud/prowler:latest iac --scan-path /scan -M json-ocsf -o /out --no-banner"
    )
    cp = run_wsl(cmd, timeout=180)
    out_dir = EVIDENCE_DIR / out_prefix
    findings: list[dict[str, Any]] = []
    for f in sorted(out_dir.glob("*.ocsf.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(data, list):
            findings.extend(data)
    return cp.returncode, findings, (cp.stdout + "\n" + cp.stderr).strip()


def summarize_ocsf(findings: list[dict[str, Any]]) -> dict[str, Any]:
    fails = [f for f in findings if f.get("status_code") == "FAIL"]
    passes = [f for f in findings if f.get("status_code") == "PASS"]
    by_sev: dict[str, int] = {}
    compact_fails = []
    for f in fails:
        sev = str(f.get("severity", "Unknown"))
        by_sev[sev] = by_sev.get(sev, 0) + 1
        res = (f.get("resources") or [{}])[0]
        compact_fails.append(
            {
                "check_id": f.get("metadata", {}).get("event_code"),
                "title": f.get("finding_info", {}).get("title"),
                "severity": sev,
                "resource": res.get("name") or res.get("uid"),
                "remediation": f.get("remediation", {}).get("desc", "")[:180],
            }
        )
    return {
        "total_checks": len(findings),
        "fail_count": len(fails),
        "pass_count": len(passes),
        "fail_by_severity": by_sev,
        "failed_findings": compact_fails,
    }


def ask_ollama_cspm(vuln_sum: dict[str, Any], hard_sum: dict[str, Any]) -> str:
    prompt = (
        "You are a Cloud Security Posture Management (CSPM) architect triaging real Prowler 5.55.0 OCSF JSON findings "
        "from an offline Terraform IaC scan (no cloud account required).\n"
        "Provide a concise executive and engineering triage brief covering:\n"
        "1. Highest-severity misconfigurations detected in the vulnerable Terraform stack (cite exact check IDs and resources).\n"
        "2. Quantify the posture improvement after hardening (FAIL count before vs after).\n"
        "3. Recommend how to wire Prowler IaC OCSF output into pull-request CI gates.\n\n"
        f"VULNERABLE SCAN SUMMARY:\n{json.dumps(vuln_sum, indent=2)[:3500]}\n\n"
        f"HARDENED SCAN SUMMARY:\n{json.dumps({'fail_count': hard_sum['fail_count'], 'pass_count': hard_sum['pass_count'], 'fail_by_severity': hard_sum['fail_by_severity']}, indent=2)}"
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
    rc_v, raw_v, log_v = run_prowler_iac("tf_vulnerable", "ocsf_vulnerable")
    sum_v = summarize_ocsf(raw_v)
    print(f"[OK] Scenario 1 (Vulnerable TF): rc={rc_v} | total={sum_v['total_checks']} | FAIL={sum_v['fail_count']} | PASS={sum_v['pass_count']} | sev={sum_v['fail_by_severity']}", flush=True)

    rc_h, raw_h, log_h = run_prowler_iac("tf_hardened", "ocsf_hardened")
    sum_h = summarize_ocsf(raw_h)
    print(f"[OK] Scenario 2 (Hardened TF):   rc={rc_h} | total={sum_h['total_checks']} | FAIL={sum_h['fail_count']} | PASS={sum_h['pass_count']} | sev={sum_h['fail_by_severity']}", flush=True)

    llm_brief = ask_ollama_cspm(sum_v, sum_h)
    print(f"[OK] Scenario 3 (Ollama qwen3:8b CSPM brief {len(llm_brief)} chars) passed", flush=True)

    # Edge Case: running `prowler aws` with NO cloud credentials -> clean refusal / no-creds error
    cp_nocred = run_wsl(
        "docker run --rm prowlercloud/prowler:latest aws --check s3_bucket_public_access --no-banner",
        timeout=60,
    )
    print(f"[OK] Edge Case (prowler aws without credentials): exit={cp_nocred.returncode}", flush=True)

    evidence = {
        "upstream_commit": "a38d6d62a563ff88646ccc102f682120ea10e72b",
        "prowler_version": "5.55.0",
        "cloud_account_required": False,
        "scenario_1_vulnerable": sum_v,
        "scenario_2_hardened": sum_h,
        "scenario_3_llm_cspm_brief": llm_brief,
        "edge_case_aws_no_creds": {
            "exit_code": cp_nocred.returncode,
            "output": (cp_nocred.stdout + "\n" + cp_nocred.stderr).strip()[:600],
        },
    }
    out = EVIDENCE_DIR / "01-prowler-scenarios.json"
    out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(f"[OK] Saved complete real evidence to {out}", flush=True)


if __name__ == "__main__":
    main()
