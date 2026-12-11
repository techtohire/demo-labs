# Prowler 5.55.0 + Local AI Hands-On Lab (Offline Cloud Posture Triage, No Cloud Account)

Video: https://youtu.be/TRkiKpaK9JQ

## Upstream Repository
- **Repo:** https://github.com/prowler-cloud/prowler
- **Version / Pinned Commit:** `5.55.0` (`a38d6d62a563ff88646ccc102f682120ea10e72b`)
- **Upstream Copy Note:** `prowler-cloud/prowler` (13,487 files) contains nested check paths exceeding Windows's 260-character path limit during checkout, so `upstream/` is omitted here; reproduce cleanly using the official Docker image `prowlercloud/prowler:latest` (`5.55.0`).

## What This Lab Proves
- Runs official `prowlercloud/prowler:latest` (`5.55.0`) using its offline `iac` provider (`prowler iac --scan-path /scan -M json-ocsf`) with **zero cloud accounts** or AWS credentials.
- **Scenario 1 (Vulnerable AWS Terraform):** Evaluates **92 checks** -> **19 FAIL** (`10 High, 4 Medium, 5 Low`) and `73 PASS` (exit code `3`), catching public S3 ACLs (`AWS-0086..0093`), `0.0.0.0/0` SSH/RDP (`AWS-0107` x2), unencrypted/public RDS (`AWS-0080`, `AWS-0180`), and CMK encryption (`AWS-0132`).
- **Scenario 2 (Hardened AWS Terraform):** Evaluates **90 checks** -> **4 FAIL** (`1 High, 1 Medium, 2 Low`) and `86 PASS` — reducing **High FAILs by 90%** (`10 -> 1`) and **total FAILs by 79%** (`19 -> 4`).
- **Scenario 3 (Local Ollama `qwen3:8b`):** Synthesizes a 2,985-character executive & engineering CSPM triage brief grounded in real Prowler OCSF JSON with zero cloud egress.
- **Edge Case:** Running `prowler aws` with zero credentials fails closed cleanly (`exit=1`, `NoCredentialsError`).

## Quick Start (Zero Cloud Accounts)
```bash
docker pull prowlercloud/prowler:latest
python -u lab/run_scenarios.py
```

## Contents
- `lab/tf_vulnerable/main.tf` — Synthetic vulnerable AWS Terraform module.
- `lab/tf_hardened/main.tf` — Hardened AWS Terraform module using RFC 5737 bastion CIDR.
- `lab/run_scenarios.py` — End-to-end offline Prowler OCSF runner + Ollama CSPM triage + no-creds check.
- `evidence/01-prowler-scenarios.json` & `evidence/ocsf_*/*.ocsf.json` — Raw captured OCSF JSON and summaries.
