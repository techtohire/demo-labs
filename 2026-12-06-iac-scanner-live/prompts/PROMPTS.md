# Prompts and CLI Inputs (In Order)

`alphacrack/iac-scanner` (`0.5.0`) is a CLI-driven AI security agent. Rather than free-form chat prompts, it drives its internal LangChain security-analysis and fix-generation prompt templates (`prompt_version: 2026-04-18.v1`) from environment configuration, CLI flags, and the target Terraform HCL input file.

Below is every configuration, input, and CLI invocation used in order during the live Ubuntu 24.04 lab vee em run. All runs used local Ollama (`http://127.0.0.1:11434`, model `qwen3:8b`) with zero cloud API keys and zero `terraform apply`.

---

## 0. Local Model & Environment Configuration

```bash
unset OPENAI_API_KEY ANTHROPIC_API_KEY GITHUB_TOKEN GH_TOKEN

export OLLAMA_HOST="http://127.0.0.1:11434"
export IAC_PROVIDER="ollama"
export IAC_ANALYSIS_MODEL="qwen3:8b"
export IAC_FIX_MODEL="qwen3:8b"
export IAC_OLLAMA_REASONING="false"
export IAC_NO_CACHE="1"
```

- `IAC_OLLAMA_REASONING="false"` is enabled by [`lab/patches/ollama-reasoning-env.patch`](../lab/patches/ollama-reasoning-env.patch), passing `reasoning=False` to `ChatOllama` so CPU-only `qwen3:8b` skips long chain-of-thought reasoning tokens.
- `IAC_NO_CACHE="1"` forces a fresh LLM evaluation on every run.

---

## 1. Initial LLM Security Scan + AI Fix Generation

**Command:**

```bash
.venv/bin/iac-scan scan testdata \
  --provider ollama \
  --format both \
  --no-cache \
  -o out/01-initial
```

**Input passed to `iac-scanner` / `qwen3:8b` (`lab/testdata/main.tf`):**

- Synthetic 81-line AWS Terraform configuration containing four intentional risks:
  1. `aws_security_group.demo_ssh`: TCP port 22 open to `0.0.0.0/0`
  2. `aws_s3_bucket.demo_public_bucket` + `aws_s3_bucket_public_access_block` (all `false`) + `aws_s3_bucket_acl` (`public-read`)
  3. `aws_ebs_volume.demo_data_volume`: `encrypted = false`
  4. `aws_iam_policy.demo_wildcard_policy`: `Effect = "Allow"`, `Action = "*"`, `Resource = "*"`

**Observed result (`evidence/initial_cli.log`, `evidence/initial_scan_report.json`):**

- Elapsed time: **291.30s**
- `prompt_version`: `2026-04-18.v1`
- Findings: **5** (2 critical, 3 high) covering all 4 intentional risks (`iac-001` through `iac-005`)
- Generated hardened HCL2 file: `out/01-initial/fixed/main.tf` (saved in `evidence/fixed_main.tf`)

---

## 2. Re-Scan of AI-Fixed Terraform Copy (`--no-fix`)

First copy the AI-generated fix to an isolated directory (leaving the original risky fixture untouched) and diff it:

```bash
cp out/01-initial/fixed/main.tf out/02-fixed-copy/main.tf
diff -u testdata/main.tf out/02-fixed-copy/main.tf > out/02-fixed-copy/changes.diff || true
```

**Command:**

```bash
.venv/bin/iac-scan scan out/02-fixed-copy \
  --provider ollama \
  --no-fix \
  --format both \
  --no-cache \
  -o out/02-rescan
```

**Input passed to `iac-scanner` / `qwen3:8b` (`out/02-fixed-copy/main.tf`):**

- Hardened Terraform copy with SSH restricted to `192.168.1.0/24`, all four S3 public access block flags set to `true`, S3 ACL set to `bucket-owner-read`, EBS `encrypted = true`, and IAM policy scoped to `["s3:GetObject", "s3:PutObject"]` on the bucket ARN.

**Observed result (`evidence/rescan_cli.log`, `evidence/rescan_report.json`):**

- Elapsed time: **1.82s**
- `prompt_version`: `2026-04-18.v1`
- Findings: **0** (`[]`)

---

## 3. Deterministic Baseline Comparison (Checkov)

`iac-scanner[rules]` installs Checkov (`3.4.14`). We ran Checkov directly on both the risky fixture and the AI-fixed copy for an objective, deterministic comparison:

**Risky fixture command:**

```bash
.venv/bin/checkov -d testdata --framework terraform -o json --quiet --soft-fail \
  > out/03-checkov/risky-checkov.json
.venv/bin/checkov -d testdata --framework terraform --compact --quiet --soft-fail \
  > out/03-checkov/risky-checkov.txt || true
```

- Elapsed time: **3.75s**
- Observed result: **25 failed, 12 passed** (0 parse errors)

**Fixed copy command:**

```bash
.venv/bin/checkov -d out/02-fixed-copy --framework terraform -o json --quiet --soft-fail \
  > out/03-checkov/fixed-checkov.json
.venv/bin/checkov -d out/02-fixed-copy --framework terraform --compact --quiet --soft-fail \
  > out/03-checkov/fixed-checkov.txt || true
```

- Elapsed time: **3.43s**
- Observed result: **8 failed, 30 passed** (0 parse errors) — **17 failed checks resolved**, including all 4 core intentional risks.
