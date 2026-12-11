#!/usr/bin/env python3
"""Live iac-scanner v0.5.0 + local Ollama (llama3.1:8b) Terraform Security & Auto-Fix Lab (Row 17)."""
import json
import os
import subprocess
import time
from pathlib import Path

BASE = Path(r"C:\Users\superuser\ag-lab\remakes\iac-scanner")
LAB_DIR = BASE / "lab"
TF_DIR = LAB_DIR / "vulnerable_tf"
OUT_VULN = LAB_DIR / "out_vuln"
OUT_HARDENED = LAB_DIR / "out_hardened"
EVIDENCE_DIR = BASE / "evidence"
for d in (TF_DIR, OUT_VULN, OUT_HARDENED, EVIDENCE_DIR):
    d.mkdir(parents=True, exist_ok=True)

IAC_SCAN = str(BASE / ".venv" / "Scripts" / "iac-scan.exe")

VULN_MAIN_TF = '''# Synthetic AWS Terraform module (intentionally misconfigured for local iac-scanner lab)
terraform {
  required_version = ">= 1.5.0"
}

resource "aws_security_group" "netops_bastion_sg" {
  name        = "netops-bastion-sg"
  description = "Allow SSH from anywhere (intentionally risky lab fixture)"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_s3_bucket" "netops_config_backups" {
  bucket = "synthetic-netops-backups-lab-2026"
  acl    = "public-read"
}

resource "aws_db_instance" "netops_inventory_db" {
  identifier          = "netops-inventory-db"
  engine              = "postgres"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  username            = "netadmin"
  password            = "HardcodedLabDbPass2026!"
  publicly_accessible = true
  storage_encrypted   = false
  skip_final_snapshot = true
}
'''


def run_cmd(args, env, timeout=240):
    t0 = time.time()
    p = subprocess.run(args, capture_output=True, text=True, env=env, timeout=timeout)
    return {
        "cmd": " ".join(args),
        "returncode": p.returncode,
        "elapsed_seconds": round(time.time() - t0, 2),
        "stdout": p.stdout[-4000:],
        "stderr": p.stderr[-2000:],
    }


def main():
    t0 = time.time()
    (TF_DIR / "main.tf").write_text(VULN_MAIN_TF, encoding="utf-8")

    env = os.environ.copy()
    env["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    env["IAC_ANALYSIS_MODEL"] = "llama3.1:8b"
    env["IAC_FIX_MODEL"] = "llama3.1:8b"
    env["PYTHONIOENCODING"] = "utf-8"

    ver = run_cmd([IAC_SCAN, "--version"], env, timeout=30)

    # Scenario 1: Full local Ollama scan + AI fix generation + JSON & SARIF 2.1.0 + --fail-on high
    s1 = run_cmd(
        [
            IAC_SCAN, "scan", str(TF_DIR),
            "--provider", "ollama",
            "--format", "both",
            "--fail-on", "high",
            "--no-cache",
            "-o", str(OUT_VULN),
        ],
        env,
        timeout=300,
    )
    print("S1 vulnerable scan rc:", s1["returncode"], "elapsed:", s1["elapsed_seconds"])

    # Verify original main.tf was NEVER overwritten (safe non-destructive output to fixed/)
    original_untouched = (TF_DIR / "main.tf").read_text(encoding="utf-8") == VULN_MAIN_TF

    # Inspect generated JSON report, SARIF report, and fixed/main.tf
    json_reports = list(OUT_VULN.glob("*.json"))
    sarif_reports = list(OUT_VULN.glob("*.sarif*"))
    fixed_files = list((OUT_VULN / "fixed").rglob("*.tf")) if (OUT_VULN / "fixed").exists() else []

    s1_json = json.loads(json_reports[0].read_text(encoding="utf-8")) if json_reports else None
    s1_sarif_size = sarif_reports[0].stat().st_size if sarif_reports else 0
    fixed_tf_text = fixed_files[0].read_text(encoding="utf-8") if fixed_files else ""

    # Scenario 2: Re-scan the AI-generated fixed/main.tf with --no-fix --fail-on high
    s2 = None
    s2_json = None
    if fixed_files:
        s2 = run_cmd(
            [
                IAC_SCAN, "scan", str(fixed_files[0].parent),
                "--provider", "ollama",
                "--format", "json",
                "--no-fix",
                "--fail-on", "high",
                "--no-cache",
                "-o", str(OUT_HARDENED),
            ],
            env,
            timeout=240,
        )
        print("S2 rescan fixed rc:", s2["returncode"], "elapsed:", s2["elapsed_seconds"])
        s2_reports = list(OUT_HARDENED.glob("*.json"))
        if s2_reports:
            s2_json = json.loads(s2_reports[0].read_text(encoding="utf-8"))

    # Scenario 3 (Guardrail): --scan-only offline deterministic mode (zero LLM calls)
    s3 = run_cmd(
        [
            IAC_SCAN, "scan", str(TF_DIR),
            "--scan-only",
            "-o", str(LAB_DIR / "out_scan_only"),
        ],
        env,
        timeout=60,
    )
    print("S3 --scan-only rc:", s3["returncode"], "elapsed:", s3["elapsed_seconds"])

    report = {
        "upstream_repo": "https://github.com/alphacrack/iac-scanner",
        "upstream_commit": "639f90a",
        "iac_scan_version": ver["stdout"].strip(),
        "ollama_model": "llama3.1:8b (127.0.0.1:11434)",
        "original_main_tf_untouched": original_untouched,
        "scenario1_vulnerable_scan_and_fix": {
            "run": s1,
            "json_report": s1_json,
            "sarif_bytes": s1_sarif_size,
            "fixed_files": [str(p.name) for p in fixed_files],
            "fixed_tf_preview": fixed_tf_text[:3000],
        },
        "scenario2_rescan_fixed_tf": {
            "run": s2,
            "json_report": s2_json,
        },
        "scenario3_scan_only_guardrail": s3,
        "total_elapsed_seconds": round(time.time() - t0, 2),
    }

    out = EVIDENCE_DIR / "01-iac-scanner-scenarios.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
