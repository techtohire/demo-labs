# iac-scanner - AI agent reviews Terraform for security, writes the fix (local lab)

Companion lab for the Network Technician video: https://youtu.be/_jpKKI-E-Qc

- Upstream project: https://github.com/alphacrack/iac-scanner
- Upstream source copy: `upstream/iac-scanner/` (copied from https://github.com/alphacrack/iac-scanner at commit `b8ce1e20777575818225fd762414af9c001d6ca0`; tag v0.5.0)
- Pinned ref: `b8ce1e20777575818225fd762414af9c001d6ca0`

## What the demo does

In this hands-on demo I put iac-scanner, an open-source terminal AI agent for infrastructure-as-code security, to work on a deliberately risky Terraform file. The whole thing runs locally: the agent only parses and scans synthetic Terraform, with no cloud account, no terraform apply, and no real resources created.

Running in hybrid mode, the agent first uses the Checkov rule engine to produce grounded findings, then has a language model review the same code and add its own findings with a severity and a plain-English explanation of the blast radius. Together they flag seven high and critical problems: SSH and RDP open to the entire internet, a database port exposed to the world, a world-readable storage bucket, a missing public-access block, and a database that is publicly accessible and unencrypted. The database-port-to-the-world risk is one the model caught on its own, because the rule engine has no dedicated check for it.

The agent then writes a corrected Terraform file into a review folder (it never overwrites your files). The fix restricts SSH and RDP to the intended admin and management networks, limits the database port to the web tier only, narrows outbound rules, makes the bucket private and adds a public-access block, and makes the database private and encrypted. A rescan confirms that every high and critical finding is gone and the continuous-integration gate passes; the items that remain are lower-severity hardening follow-ups.

Only real captured output is shown. The model is a standard hosted model; a small compatibility shim adapts the agent's output schema for the model API, and the agent's own code is unmodified (disclosed on screen).

## What is synthetic or shimmed

`lab-tf/main.tf`: an "edge" network with deliberate misconfigs -
- aws_security_group.edge_web: ingress 22 (SSH) and 3389 (RDP) from 0.0.0.0/0; 443 from 0.0.0.0/0 (ok); egress all.
- aws_security_group.edge_db: ingress 5432 (PostgreSQL) from 0.0.0.0/0.
- aws_s3_bucket_acl.edge_logs: acl=public-read; no public-access block.
- aws_db_instance.edge: publicly_accessible=true, storage_encrypted=false, hardcoded password.
- Intended admin/mgmt nets: 192.0.2.0/24, 198.51.100.0/24; VPC 203.0.113.0/24 (all RFC5737).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12 recommended (use `uv venv --python 3.12`; checkov + langchain wheels install clean).
- An LLM provider. This demo used OpenAI gpt-4.1 via your machine's OPENAI_API_KEY
  (`export IAC_ANALYSIS_MODEL=gpt-4.1 IAC_FIX_MODEL=gpt-4.1`).
- Checkov for hybrid mode (pulled in by the `[rules]` extra).

### Install steps (as used in the demo)

**Install (what worked)**

```
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install "iac-scanner[rules]"      # iac-scan 0.5.0 + checkov 3.4.x
```

**COMPAT SHIM (important, agent code unmodified)**

iac-scanner's analysis step calls `llm.with_structured_output(FindingsList)` where FindingsList
is a pydantic `RootModel[list[Finding]]` - a top-level JSON **array**. OpenAI's structured-output
/ function-calling API requires the root schema to be an **object** (400:
"schema must be ... object, got array"). Fix WITHOUT touching iac-scanner: an external
`sitecustomize.py` (on PYTHONPATH) monkeypatches `ChatOpenAI.with_structured_output` so that when
the schema is a RootModel it wraps it in a one-field object (`{"root": [...]}`) for the OpenAI
call and unwraps the result back into the RootModel. Standard "wrap arrays in an object" pattern;
the agent package is unmodified. (json_mode is not viable - OpenAI requires the word "json" in the
prompt, which would mean editing the agent's prompt.) The fix step uses plain text, unaffected.

### Versions recorded

- Upstream: `b8ce1e20777575818225fd762414af9c001d6ca0` (tag v0.5.0)
- Python / Node / tool versions mentioned in the notes: `Python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

```
export IAC_ANALYSIS_MODEL=gpt-4.1 IAC_FIX_MODEL=gpt-4.1 IAC_NO_CACHE=1
# scan + AI fix, fail the build on HIGH+:
iac-scan scan ./lab-tf --provider openai --rules-engine checkov --fail-on high -o ./out
# rescan the fixed tree (findings only):
cp out/fixed/main.tf fixed-tf/main.tf
iac-scan scan ./fixed-tf --provider openai --rules-engine checkov --no-fix --fail-on high -o ./out-rescan
```

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/iac-scanner/`: copy of the upstream repository (no `.git`) at `b8ce1e20777575818225fd762414af9c001d6ca0`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `iac-scanner/.gitleaks.toml`
  - `iac-scanner/src/iac_scanner/scanners/_filters.py`
  - `iac-scanner/tests/test_filters.py`
  - `iac-scanner/tests/test_scanners_edge.py`
