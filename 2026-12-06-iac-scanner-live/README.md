# iac-scanner Live-Lab Demo (Local Ollama `qwen3:8b` + Checkov Comparison)

Hands-on local security lab demonstrating **[alphacrack/iac-scanner](https://github.com/alphacrack/iac-scanner)** — an open-source terminal AI agent for Infrastructure-as-Code (IaC) security — running 100% offline against a local Ollama `qwen3:8b` model inside an Ubuntu 24.04 lab vee em.

> **Scope & Safety:** This lab scans a single synthetic, intentionally vulnerable Terraform file (`lab/testdata/main.tf`) using local files only. No cloud account, no cloud API keys, and no `terraform apply` are used anywhere in this lab.

---

## What `iac-scanner` Is

`iac-scanner` (`iac-scan` CLI) is an open-source Python CLI tool that detects IaC files (such as Terraform HCL), sends them through a LangChain-backed LLM security analysis pipeline, outputs structured JSON and SARIF reports, and can automatically generate hardened replacement files. Its optional `[local]` extra adds local Ollama support via `langchain-ollama`, and its optional `[rules]` extra installs **Checkov** as a deterministic policy-as-code engine for side-by-side comparison.

- **Upstream repository:** https://github.com/alphacrack/iac-scanner

---

## Exact Pinned Versions (Observed Live)

All versions below were installed from official PyPI packages and verified in `evidence/versions.txt` and `evidence/pip_freeze.txt`:

| Component | Exact Version |
| --- | --- |
| Python | `3.12.3` |
| Ollama | `0.40.21` (local loopback `http://127.0.0.1:11434`, model `qwen3:8b`) |
| `iac-scanner[local,rules]` | `0.5.0` (`iac-scan, version 0.5.0`, `prompt_version: 2026-04-18.v1`) |
| `checkov` | `3.4.14` |
| `langchain-ollama` | `0.3.10` |
| `ollama` (Python client) | `0.6.5` |
| `langchain` | `0.3.30` |
| `langchain-core` | `0.3.86` |
| `pydantic` | `2.14.4` |
| `click` | `8.5.1` |
| `tiktoken` | `0.14.0` |

### Disclosed Minimal Patch

Upstream `iac-scanner==0.5.0` instantiates `ChatOllama` without exposing Ollama's `reasoning` toggle. On CPU-only hardware, `qwen3:8b` emits long chain-of-thought reasoning tokens by default, making scans dramatically slower. Rather than vendoring upstream source, we apply a small opt-in patch stored in [`lab/patches/ollama-reasoning-env.patch`](lab/patches/ollama-reasoning-env.patch) to the installed `iac_scanner/llm/providers.py` inside the virtual environment:

- Adds `IAC_OLLAMA_REASONING=false` (passes `reasoning=False` to `ChatOllama`)
- Adds optional `IAC_OLLAMA_NUM_PREDICT` support

When `IAC_OLLAMA_REASONING` is unset, upstream behavior is unchanged.

---

## Synthetic Risky Terraform Fixture

[`lab/testdata/main.tf`](lab/testdata/main.tf) is a compact 81-line valid HCL2 file containing four intentional cloud misconfigurations (using only fake names `demo-lab` / `example.invalid` and zero secrets):

1. **Open SSH security group** (`aws_security_group.demo_ssh`): TCP port 22 open to `0.0.0.0/0`.
2. **Public S3 storage bucket** (`aws_s3_bucket.demo_public_bucket`): all four `aws_s3_bucket_public_access_block` flags set to `false` and `aws_s3_bucket_acl` set to `public-read`.
3. **Unencrypted EBS volume** (`aws_ebs_volume.demo_data_volume`): `encrypted = false`.
4. **Wildcard IAM policy** (`aws_iam_policy.demo_wildcard_policy`): `Effect = "Allow"`, `Action = "*"`, `Resource = "*"`.

---

## Install Steps Used

Inside the Ubuntu 24.04 lab vee em (with Ollama already serving `qwen3:8b` on `127.0.0.1:11434`):

```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
SITE_PACKAGES="$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
patch -p1 -d "$SITE_PACKAGES" < patches/ollama-reasoning-env.patch
```

---

## How to Run

### 1. Full End-to-End Demo (`lab/run_demo.sh`)

From a fresh working directory containing the `lab/` files:

```bash
./run_demo.sh
```

`lab/run_demo.sh` unsets all cloud API keys (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GITHUB_TOKEN`, `GH_TOKEN`), creates `.venv`, installs the pinned packages from `lab/requirements.txt`, applies `lab/patches/ollama-reasoning-env.patch`, records exact versions, and executes:

1. Initial `iac-scan` scan + AI fix generation on `testdata/main.tf` using local `qwen3:8b` (`IAC_OLLAMA_REASONING=false`).
2. Copy of the AI-generated fix (`out/01-initial/fixed/main.tf`) to `out/02-fixed-copy/main.tf` (leaving the original fixture untouched), unified diff (`out/02-fixed-copy/changes.diff`), and `iac-scan --no-fix` re-scan.
3. Deterministic **Checkov** scan on both `testdata/main.tf` and `out/02-fixed-copy/main.tf`.
4. Side-by-side comparison report via `lab/compare_results.py`.

For exact live-terminal steps in a fresh `~/iac-lab` directory, see [`lab/ONCAMERA.md`](lab/ONCAMERA.md).

### 2. Verification Checks (`tests/run_checks.sh`)

```bash
bash tests/run_checks.sh
# Optionally include evidence hygiene checks:
bash tests/run_checks.sh --evidence-dir ./evidence
```

Observed result (`evidence/checks_output.txt`): **13 passed, 0 failed** (exit code `0`).

---

## What We Observed (Exact Timings & Results)

All numbers below come directly from the live vee em run saved in [`evidence/`](evidence/):

### Measured Timings (`evidence/timings.json`)

| Step | Tool / Model | Elapsed Time |
| --- | --- | --- |
| Initial scan + AI fix generation | `iac-scan` (`ollama` / `qwen3:8b`, `reasoning=false`) | **291.30s** (~4m 51s) |
| Re-scan of AI-fixed copy (`--no-fix`) | `iac-scan` (`ollama` / `qwen3:8b`, `reasoning=false`) | **1.82s** |
| Deterministic scan (risky fixture) | `checkov 3.4.14` | **3.75s** |
| Deterministic scan (fixed copy) | `checkov 3.4.14` | **3.43s** |

### Findings Before vs. After AI Fixes (`evidence/summary.txt`)

| Engine | Risky Fixture | After AI Fix | Delta |
| --- | --- | --- | --- |
| `iac-scanner` (`qwen3:8b`) | **5 findings** (2 critical, 3 high) | **0 findings** | 5 resolved |
| `checkov` (deterministic rules) | **25 failed**, 12 passed (0 parse errors) | **8 failed**, 30 passed (0 parse errors) | **17 failed checks resolved** |

#### `iac-scanner` Initial Findings (`evidence/initial_scan_report.json`)

1. `[critical]` `iac-001` — Open SSH access to all IPs (`0.0.0.0/0`) (`main.tf:12`)
2. `[high]` `iac-002` — Public S3 bucket with `public-read` ACL (`main.tf:24`)
3. `[high]` `iac-003` — Public access block disabled on S3 bucket (`main.tf:28`)
4. `[high]` `iac-004` — Unencrypted EBS volume (`main.tf:44`)
5. `[critical]` `iac-005` — Wildcard IAM policy with full permissions (`main.tf:56`)

#### AI-Generated Fixes Applied (`evidence/fixes.diff`)

- **SSH security group:** Restricted `cidr_blocks` from `["0.0.0.0/0"]` to `["192.168.1.0/24"]`.
- **S3 public access block:** Changed all four block flags (`block_public_acls`, `block_public_policy`, `ignore_public_acls`, `restrict_public_buckets`) from `false` to `true`.
- **S3 bucket ACL:** Changed `acl` from `"public-read"` to `"bucket-owner-read"`.
- **EBS volume:** Changed `encrypted` from `false` to `true`.
- **IAM policy:** Replaced `Action = "*"` and `Resource = "*"` with `["s3:GetObject", "s3:PutObject"]` scoped to the bucket ARN and its objects (`demo-lab-public-artifacts-example-invalid` and `/*`).

#### Core 4 Intentional Risks Verified by Checkov

| Intentional Risk | Checkov Checks Before | After AI Fix |
| --- | --- | --- |
| Open SSH port 22 | `CKV_AWS_24` | **RESOLVED** |
| Public S3 bucket | `CKV_AWS_20`, `CKV_AWS_53`, `CKV_AWS_54`, `CKV_AWS_55`, `CKV_AWS_56` | **RESOLVED** |
| Unencrypted EBS volume | `CKV_AWS_3` | **RESOLVED** |
| Wildcard IAM policy | `CKV_AWS_62`, `CKV_AWS_63`, `CKV_AWS_355` | **RESOLVED** |

The **8 remaining Checkov failures** on the fixed copy are defense-in-depth hardening checks beyond the four core risks: S3 access logging (`CKV_AWS_18`), S3 versioning (`CKV_AWS_21`), S3 cross-region replication (`CKV_AWS_144`), S3 KMS default encryption (`CKV_AWS_145`), S3 lifecycle configuration (`CKV2_AWS_61`), S3 event notifications (`CKV2_AWS_62`), EBS customer-managed KMS key (`CKV_AWS_189`), and attaching the security group to a resource (`CKV2_AWS_5`).

---

## Limits and Caveats

- **CPU-only local LLM latency:** On a CPU-only vee em, `qwen3:8b` took **291.30s** (~4m 51s) for the initial scan-plus-fix pass even with thinking disabled (`IAC_OLLAMA_REASONING=false`). By contrast, the warm `--no-fix` re-scan completed in **1.82s**, and deterministic Checkov ran in **3.43–3.75s**.
- **Patch required for `qwen3:8b` thinking control:** Upstream `iac-scanner==0.5.0` does not pass `reasoning=False` to `ChatOllama`; `lab/patches/ollama-reasoning-env.patch` is needed to avoid multi-minute chain-of-thought stalls on CPU.
- **Small-model metadata quirks:** `qwen3:8b` assigned `CWE-732` and `CIS AWS 1.20` to all five findings and reported approximate line numbers (`12, 24, 28, 44, 56`) rather than exact HCL block lines. Always review AI-generated findings and diffs before applying them.
- **Complementary strengths:** `iac-scanner` quickly generated valid, clean HCL2 remediations that eliminated all four major risks in one pass, while Checkov caught 8 additional compliance/hardening rules in under 4 seconds. Combining an LLM fixer with a deterministic policy engine gives the best coverage.

---

## Repository Layout

- `lab/requirements.txt` — Pinned official PyPI packages
- `lab/patches/ollama-reasoning-env.patch` — Minimal opt-in `ChatOllama` reasoning-toggle patch
- `lab/testdata/main.tf` — Synthetic risky Terraform fixture (no cloud account, no `terraform apply`)
- `lab/run_demo.sh` — End-to-end automated demo script
- `lab/compare_results.py` — Side-by-side LLM vs. Checkov comparison script
- `lab/ONCAMERA.md` — Ordered shell commands and rough timings for running live in a fresh `~/iac-lab`
- `tests/run_checks.sh` — Automated verification assertions (13 checks)
- `evidence/` — Sanitized raw outputs, reports, diffs, timings, and verification logs
- `prompts/PROMPTS.md` — Exact CLI invocations, environment inputs, and observed outputs in order
- `narration.txt` — Spoken walkthrough written strictly from observed results

---

## Live on-camera run (2026-12-06 remake)

The video was recorded live in a fresh lab vee em restored from a clean checkpoint, in `~/iac-lab`. Differences from the runbook above:

- The stock Ubuntu image has no `python3.12-venv`, so `python3 -m venv` fails. On camera the venv is created with `uv` (`uv venv --python 3.12 .venv`, `uv pip install -r requirements.txt`) instead of installing system packages.
- `lab/live/show_findings.py` and `lab/live/checkov_ids.sh` print the report and the Checkov results compactly. `run_demo.sh` is not used on camera.

Observed results (raw output in `evidence/on-camera/`):

| Step | Result |
| --- | --- |
| Scan + AI fix, local `qwen3:8b`, reasoning off | 5 findings (2 critical, 3 high), 403 s on CPU |
| Re-scan of the fixed copy (`--no-fix`) | 0 findings, 41 s |
| Checkov, risky fixture | Passed 12, Failed 25 |
| Checkov, AI-fixed copy | Passed 30, Failed 8 (all 4 planted risks resolved) |

Review notes on the AI fix: resources were renamed (in real Terraform state that means destroy and recreate unless `moved` blocks are added), the new SSH CIDR is a model-invented placeholder, the IAM policy lists two guessed actions, and 8 Checkov hardening checks still fail (KMS CMK, access logging, versioning, lifecycle, replication, event notifications, SG attachment). `evidence/on-camera/video_spec.py` is the exact narration and command script used for the recording.
