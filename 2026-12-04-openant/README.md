# OpenAnt — two-stage AI AppSec agent (find / validate / fix / rescan) (2026-12-04)

Companion lab for the Network Technician video: https://youtu.be/9FzluhPkJXY

- Upstream project: https://github.com/knostic/OpenAnt
- Upstream source copy: `upstream/OpenAnt/` (copied from https://github.com/knostic/OpenAnt at commit `22c2003a1cc181a4a564ce55aba575f1a77afb85`; default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Pinned ref: `22c2003a1cc181a4a564ce55aba575f1a77afb85`

## What the demo does

A hands-on walkthrough of OpenAnt, an open-source two-stage AI application-security agent. We point it at a tiny, deliberately vulnerable web app that we built ourselves and run locally on loopback. Stage one uses a language model to detect potential vulnerabilities in the source; stage two simulates a remote attacker to throw out false positives, so only findings that survive are reported. OpenAnt flags two critical bugs - an OS command injection and a SQL injection - and its attacker stage confirms both. We then validate them ourselves against the running app, let OpenAnt's Auto Patcher propose a fix for each (with a trust report), apply the fixes, and rescan to confirm the app comes back clean.

Ground rule, on screen throughout: you only scan or test systems you own or are explicitly authorized to test. The target app is ours, built for this lab; it runs on the loopback interface only, nothing leaves the sandbox, and every address shown is from the documentation ranges reserved for examples.

## What is synthetic or shimmed

- A tiny Flask app `networktool` (app.py) with two planted bugs:
  - `/ping?host=` -> `subprocess.check_output("ping -c 1 " + host, shell=True)` = CWE-78 OS command injection.
  - `/lookup?name=` -> `"...WHERE name = '" + name + "'"` via `con.execute` = CWE-89 SQL injection.
- Bind 127.0.0.1 only. All sample data uses RFC5737 docs addresses (192.0.2.x, 198.51.100.x).
- Validate: `;id` and `;cat <file>` through /ping (command exec + file read), `' OR '1'='1` through /lookup (table dump).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Go 1.25+ to build the CLI (box had go1.27.3).
- Python 3 (a managed venv is auto-created at ~/.openant/venv on first run and installs the `openant` package from the repo's libs/openant-core).
- An LLM provider. First-class adapters: `openai`, `anthropic`, `google`, `openrouter`, `ollama`, `bedrock`. We used OpenAI gpt-4.1 across all 7 phases. OPENAI_API_KEY-backed billing (NOT the ChatGPT subscription).
- Docker is ONLY needed for the opt-in dynamic-test phase and the opt-in existing-test comparison. The core detect+verify+patch loop runs WITHOUT Docker (use `--skip-dynamic-test`).

### Install steps (as used in the demo)

**Install / build**

```
git clone --depth 1 https://github.com/knostic/OpenAnt.git
cd OpenAnt/apps/openant-cli && make build         # -> bin/openant (Go)
ln -sf "$PWD/bin/openant" /usr/local/bin/openant
```

**LLM config (v2, all-OpenAI)**

Write ~/.config/openant/config.json ($schema_version 2). All seven phases must be listed:
app_context, llm_reach, enhance, analyze, verify, dynamic_test, report. Example: every phase ->
{"provider":"openai","model":"gpt-4.1"}, with llm_providers.openai = {"type":"openai","api_key":"sk-..."}.
`openant setup llm` is an interactive wizard that writes the same file. The built-in `openant-default`
config is Claude-only, so you MUST supply a config (or --api-key) to run on OpenAI.

### Versions recorded

- Upstream: `22c2003a1cc181a4a564ce55aba575f1a77afb85` (default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Python / Node / tool versions mentioned in the notes: `Go 1.25`, `go1.27`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (the full find->validate->fix->rescan loop)**

1. Scan (Stage 1 + Stage 2): `openant scan <repo> --verify --skip-dynamic-test -l python`
   - `--verify` is REQUIRED to turn on Stage 2 (off by default; scan otherwise reports Stage-1-only).
   - Produces SUMMARY_REPORT.md + pipeline_output.json under a ./lab* dir (path printed at the end).
2. Validate live (your own call, not OpenAnt): run the target app on loopback and exploit the finding.
3. Patch: `openant patch <pipeline_output.json> --finding-id <ID> --repo-root <repo> -o <outdir>`
   - Emits a unified diff ("Proposed patch") + a Trust Report markdown with a DEPLOY/REVIEW/REJECT verdict.
4. Apply the diff, restart the app, re-exploit (should fail), then re-run the scan from step 1 to confirm 0 vulnerable.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/OpenAnt/`: copy of the upstream repository (no `.git`) at `22c2003a1cc181a4a564ce55aba575f1a77afb85`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `OpenAnt/apps/openant-cli/internal/config/maskkey_test.go`
  - `OpenAnt/libs/openant-core/tests/test_issue212_refusal_reason_coverage.py`
  - `OpenAnt/libs/openant-core/tests/test_issue852_bedrock_api_version_pin.py`
  - `OpenAnt/libs/openant-core/tests/test_llm_round4_fixes.py`
  - `OpenAnt/libs/openant-core/tests/test_llm_round5_fixes.py`
