# Semgrep MCP — an LLM agent (gpt-4.1) acts as an MCP CLIENT of Semgrep's official MCP server: it scans a synthetic vulnerable "network inventory" app we own, triages findings, WRITES a custom org rule (Netmiko hardcoded password), fixes the code, and re-scans 11 findings -> 0 with the app's tests passing

Companion lab for the Network Technician video: https://youtu.be/CA4jGL5KAtQ

- Upstream project: https://github.com/semgrep/semgrep
- Upstream source: NOT copied (repository is larger than ~300 MB). Clone it at the pinned commit: `git clone https://github.com/semgrep/semgrep && cd semgrep && git checkout 009c04115dde67c5ebc25d35e19a00507067b7f2` (tag v1.188.0)
- Pinned ref: `009c04115dde67c5ebc25d35e19a00507067b7f2`

## What the demo does

What happens when you give an AI agent a real static analysis engine instead of asking it to "look for bugs"? In this video an LLM agent (gpt-4.1) acts as a client of Semgrep's official MCP server and runs a full find-and-fix security loop on a small, deliberately vulnerable app that we own.

Semgrep is a fast, open-source, deterministic static analysis engine with thousands of security rules. Its MCP server wraps the engine so any MCP client can call it as a tool. One note on the exact repository: the standalone Semgrep MCP project has been deprecated and folded into the main Semgrep repository, which is the canonical URL on the cards and below. The scanning tools work locally with no Semgrep account.

The target is a tiny "network inventory" web app written for this lab. It is deliberately seeded with classic vulnerability classes framed for network tooling: a hardcoded cloud credential, a command-injection endpoint that shells out, a SQL query built by string concatenation, an unsafe deserialization call, an outbound request with certificate verification disabled, and weak password hashing. It also connects to devices with a hardcoded password, an organization-specific pattern that no public rule catches. Every address is from the documentation ranges, every name ends in .example, and every credential is fake. We only scan systems we own.

Watch the agent work, entirely through the MCP server:
- It scans and triages every finding as a true or false positive, with a reason.
- It writes a custom Semgrep rule to catch the org-specific hardcoded device password, and confirms the rule fires on the real line.
- It fixes every true positive: moving secrets to the environment, validating input and dropping the shell, parameterizing the SQL, using safe deserialization, enabling certificate verification, and replacing the weak hash with a salted PBKDF2 hash.
- It re-scans and drives the finding count from eleven to zero.
- It runs the app's test suite to prove the fixes did not break anything.

The lesson: MCP lets an agent combine the judgment of a language model with the determinism of a real scanner as the source of truth, including custom rules you can teach it in seconds, plus a fix-and-verify loop. Everything shown is real captured output on a synthetic app you own.

## What is synthetic or shimmed

No Semgrep account needed. The MCP scan tools (semgrep_scan, semgrep_scan_with_custom_rule, security_check) run locally; only the Cloud Platform tools (semgrep_findings) require SEMGREP_APP_TOKEN, which we do NOT use. Registry packs (auto, p/gitleaks) fetch rules over the network but need no login.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

### Install steps (as used in the demo)

**Setup (all on vdc /tmp)**

- uv venv py3.12; `uv pip install semgrep semgrep-mcp flask requests pyyaml pytest openai mcp`.
- DISCLOSED env pin: semgrep-mcp 0.9.0 pins mcp==1.12.2, and that mcp needs a mid-2.x pydantic; the fresh resolve pulled too-new pydantic -> FastMCP/`eval_type_backport` ImportError. Fixed by pinning mcp==1.12.2 + pydantic==2.9.2. This is a dependency-resolution pin only; the MCP server + semgrep engine run UNMODIFIED. (Also tried `uvx semgrep-mcp`; same pin needed.)

### Versions recorded

- Upstream: `009c04115dde67c5ebc25d35e19a00507067b7f2` (tag v1.188.0)
- Python / Node / tool versions mentioned in the notes: `mcp==1.12.2`, `pydantic==2.9.2.`
- `requirements.txt` in this folder is the `pip freeze` of the environment the demo ran in.

## Run the lab

**The agent (MCP client) — ./lab/agent/semgrep_agent.py**

gpt-4.1 driven as an MCP client (mcp.ClientSession over stdio; server = `python -m semgrep_mcp -t stdio`). OpenAI tools: scan(config) + scan_custom_rule(rule) [both call the MCP server over the CURRENT repo files], plus local read_file / write_file / run_tests. System prompt enforces the workflow: scan auto + p/gitleaks -> triage TP/FP -> write a custom Netmiko rule and CONFIRM it fires on the unfixed code -> fix every TP (incl. netconnect.py) -> re-scan all three to 0 -> run tests.

**The run (REAL captured — logs_agent_run.log; independently re-verified)**

- semgrep_scan config=auto -> 9 findings: app.py:31 subprocess-shell-true/dangerous-subprocess-use/subprocess-injection; app.py:40 tainted-sql-string x2 + sqlalchemy-execute-raw-query; app.py:48 insecure-deserialization; app.py:55 disabled-cert-validation; app.py:62 md5-used-as-password.
- semgrep_scan config=p/gitleaks -> 1: app.py:15 aws-access-token.
- Agent triage: all 10 TRUE positives (one-line reasons each).
- Custom rule (pattern: ConnectHandler(..., password="...", ...)) via semgrep_scan_with_custom_rule -> 1 finding at netconnect.py:8 (TRUE positive). (First attempt the model wrote an invalid metavariable-pattern; prompt was strengthened with correct string-literal-ellipsis syntax + a "confirm it fires before fixing" requirement, then it worked.)
- Agent fixed app.py + netconnect.py (creds->os.environ, input validation + subprocess.run list no shell, parameterized SQL, yaml.safe_load + 400, verify=True, salted pbkdf2_hmac sha256).
- Re-scan: auto 0, p/gitleaks 0, custom 0  => 11 -> 0.
- run_tests: 5 passed. Independent re-verification outside the agent: combined scan 0 findings + pytest 5/5 pass on the agent's final code.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `requirements.txt`: package versions used.
- Upstream copy omitted: the repository exceeds ~300 MB. Clone it yourself: `git clone https://github.com/semgrep/semgrep && cd semgrep && git checkout 009c04115dde67c5ebc25d35e19a00507067b7f2`.
