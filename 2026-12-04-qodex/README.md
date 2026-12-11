# QodeX (QodeXcli) — local-first agentic coding CLI

Companion lab for the Network Technician video: https://youtu.be/r4FNclg_pWY

- Upstream project: https://github.com/QodeXcli/QodeX
- Upstream source copy: `upstream/QodeX/` (copied from https://github.com/QodeXcli/QodeX at commit `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`; local-clone HEAD used in demo)
- Pinned ref: `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`

## What the demo does

QodeX is an open-source, local-first coding agent that runs in your terminal. You give it a task in plain English and it reads, writes, edits, and tests real code on your machine, rather than just chatting about it. By default it runs on a local model, with cloud models as an opt-in. In this hands-on demo we give QodeX one concrete, network-relevant job and watch it work start to finish.

The task: build a small Python tool that audits a Cisco IOS running-config for insecure settings, write tests for it, and make the tests pass. QodeX plans the work, reads a sample config, writes the auditor (flagging Telnet on VTY and console lines, weak or default SNMP communities, Type-7 reversible passwords, and an HTTP server left on without HTTPS), and writes one pytest test per category.

This is an honest, unedited agent session: the first test run fails all four tests, and you watch QodeX use its fix-and-test loop to read each failure, edit the code, and re-run until all four tests pass. Finally it runs the finished tool on the full sample config and flags every planted problem. Everything runs locally in a scratch folder against a synthetic configuration.

## What is synthetic or shimmed

- A hand-written `sample-running-config.txt` (RFC5737 192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24) seeded with: `enable password 7 ...`, `username ... password 7 ...`, `line ... password 7 ...` (type-7); `snmp-server community public RO` / `private RW` (weak/default); `transport input telnet ssh` and `transport input telnet` (telnet on VTY); `ip http server` + `no ip http secure-server`.
- QodeX plans -> reads the config -> writes `config_audit.py` (stdlib only) -> writes `test_config_audit.py` (one pytest per category) -> first `pytest` run FAILS 4/4 -> fix 1 (accept file path OR a list of lines) -> still fails -> fix 2 (import the CATEGORY_* names) -> all 4 pass -> run the tool on the sample and flag every planted issue.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Node >= 20 (box has v24), `git`, and C/C++ build tools: **`make` + `g++` (build-essential)** are required — `npm install` compiles the native `better-sqlite3` module and fails with `not found: make` / gyp errors without them. (On a fresh box: `sudo apt-get install -y make g++ build-essential`.)
- A model: either a local Ollama/LM Studio endpoint, OR a cloud API key. We used cloud OpenAI `gpt-4.1` via `OPENAI_API_KEY`.

### Install steps (as used in the demo)

**Install (from source — what we used)**

```
git clone --depth 1 https://github.com/QodeXcli/QodeX.git
cd QodeX
npm install      # needs make + g++; builds better-sqlite3 + fetches esbuild
npm run build    # tsc -> bin/qodex.mjs
```
(There is also a one-line `curl install.sh | bash`, but from-source gives a pinned, inspectable tree.)

**Configure (cloud OpenAI, no local model) — `~/.qodex/config.yaml`**

```yaml
defaults:
  provider: openai
  model: gpt-4.1
  preferLocal: false
providers:
  openai:
    apiKeyEnv: OPENAI_API_KEY   # key read from env, never written to config
roles:
  subagent:
    provider: openai
    model: gpt-4.1-mini
subagents:
  mode: off
```
Env flags that help a clean headless run: `QODEX_SKIP_SETUP=1 QODEX_NO_SPLASH=1 QODEX_NO_MOTION=1`.

**IMPORTANT compat note (one small patch we had to make)**

QodeX unconditionally sends `reasoning_effort` on tasks it classifies as high-effort (see `src/agent/loop.ts` `runEffort` from `compileTaskBrief`). Its comment assumes non-supporting models ignore the field, but **real cloud OpenAI non-reasoning models (gpt-4.1) REJECT it with HTTP 400** ("Unrecognized request argument supplied: reasoning_effort"), which aborts the run. Fix: guard the send in `src/llm/providers/openai.ts` so `reasoning_effort` is only added for reasoning-capable models:
```ts
const rm = String(req.model || "");
if (req.reasoningEffort && /^(o[0-9]|gpt-5|o-)/.test(rm)) extra.reasoning_effort = req.reasoningEffort;
```
then `npm run build`. (Not needed if you drive a local Qwen model, which reads `think`, not `reasoning_effort`, or a reasoning model that accepts the field.) This is a genuine upstream gap for cloud non-reasoning OpenAI models — worth an issue/PR.

### Versions recorded

- Upstream: `498d4cd444449594c3fc80a6cd9d3b1c1e66094f` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (headless, lab) — the demo task**

In an empty scratch dir containing a synthetic `sample-running-config.txt`:
```
export PATH="<venv-with-pytest>/bin:$PATH"   # so the agent's `python3 -m pytest` works
qodex -y -p "build config_audit.py that flags insecure Cisco running-config settings (telnet, weak/default SNMP, type-7 passwords, HTTP without HTTPS), write pytest tests per category, run them, make them pass"
```
- `-p/--print` = headless single-prompt; `-y/--yes` = auto-approve permission prompts.
- Ensure a `pytest` is on PATH (we used a throwaway venv) or the agent's test command fails.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `lab/local-changes.patch`: local modifications made to the upstream checkout during the demo.
- `upstream/QodeX/`: copy of the upstream repository (no `.git`) at `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `QodeX/test/re.test.ts`
  - `QodeX/test/skill-distill.test.ts`
  - `QodeX/test/skill-witness.test.ts`
