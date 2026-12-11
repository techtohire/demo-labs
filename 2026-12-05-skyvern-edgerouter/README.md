# Skyvern: a browser agent completes an EdgeRouter change ticket

Companion lab for the Network Technician video: https://youtu.be/Hwa1LewPKfQ

This is the full-length (16:43) video; the earlier short cut has been set Private.

- Upstream project: https://github.com/Skyvern-AI/skyvern (open-source browser agent)
- Upstream source copy: `upstream/skyvern/` (copied from https://github.com/Skyvern-AI/skyvern at commit `beee47a8dda82e2675f148e1e2455124e1f2ba99`; tag v1.0.58, the release used in the demo)
- Pinned ref: `beee47a8dda82e2675f148e1e2455124e1f2ba99`

## What the demo does

Skyvern is an open-source browser agent. It reads a goal in plain English, looks at the rendered page with a vision model (gpt-4.1), and clicks and types in a real Playwright Chromium browser, so it works on consoles that have no API. That is useful for network and security engineers who are stuck with web-only firewalls, routers, and legacy appliances.

In this lab the agent is handed a change ticket against a synthetic mock "EdgeRouter ER-LAB" admin console served only on loopback. It logs in, adds a firewall rule, disables an unused interface, clicks Save & Apply, and confirms the result on the status page. On the multi-step run its first form submits are rejected by real server-side validation (source CIDR, then an unknown destination alias, then the port). It reads each error, corrects the destination to the real alias `dmz-web-01`, fixes the port, and resubmits successfully. After the run we check the router's own `state.json` independently: the rule is present, eth3 is disabled, and the config is applied.

Three captured scenarios are included:

- `s1` (read-only): log in and report the interface table. Changes nothing.
- `s2` (`agent/run_skyvern.py`): the multi-step firewall + eth3 change with validation-error recovery.
- `s3`: one ticket that makes three changes across three pages (firewall rule, DHCP scope, eth3) and confirms them.

All output in the excerpts is from real captured runs.

## What is synthetic or shimmed

The target is a mock EdgeRouter admin console (`lab/lab_server.py`) served on 127.0.0.1 only. Addresses are in the documentation ranges 192.0.2.0/24, 198.51.100.0/24 and 203.0.113.0/24. The login (`labadmin` / `Lab-Admin-123`) is an obvious lab-only credential. Nothing here is a live device or network.

Skyvern ran in its supported embedded mode (`Skyvern.local(use_in_memory_db=True)`): in-memory SQLite and a local Playwright Chromium. There is no Docker and no Postgres. The LLM provider is the built-in `OPENAI_GPT4_1` path (`ENABLE_OPENAI=true`); Skyvern itself was not patched. Artifacts (screenshots, HTML, LLM traces) were written to a temp directory and copied out before cleanup.

> Only run these tools against systems you own or are authorized to change. This lab is loopback and synthetic only.

## Installation

The commands and versions below are taken from the project's `lab/INSTALL.md` (the environment used to capture the demo), with paths rewritten to be relative to this folder and the API key shown as a placeholder.

### Prerequisites

- OS: Linux (no root required; no Docker unless you choose to use it)
- Python: 3.12.16 via `uv` 0.13.8 (Skyvern requires `>=3.11,<3.15`)
- `uv` for the standalone interpreter and venv
- An OpenAI API key for `gpt-4.1`. Set it as an environment variable; never hardcode it or commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

### Install steps (as used in the demo)

```bash
# 1) Standalone CPython 3.12
export UV_PYTHON_INSTALL_DIR=./.uvpython
uv python install 3.12            # -> cpython-3.12.16
uv venv --python 3.12 venv

# 2) Skyvern with the local server extra (brings the embedded engine)
VIRTUAL_ENV=./venv uv pip install "skyvern[server]"   # -> skyvern==1.0.58

# 3) Playwright Chromium
export PLAYWRIGHT_BROWSERS_PATH=./.pw-browsers
./venv/bin/python -m playwright install chromium
# Chrome Headless Shell 149.0.7827.55 (build 1228)

# 4) LLM provider (placeholder only; use your own key)
export OPENAI_API_KEY=your-key-here
export ENABLE_OPENAI=true
export LLM_KEY=OPENAI_GPT4_1
```

You can instead install from the copied source at `upstream/skyvern/` pinned to tag v1.0.58.

### Versions recorded

- Upstream: `beee47a8dda82e2675f148e1e2455124e1f2ba99` (tag v1.0.58)
- python: 3.12.16 (via uv 0.13.8)
- skyvern: 1.0.58 (`skyvern[server]`)
- playwright: 1.61.0, Chromium headless build 1228 (Chrome Headless Shell 149.0.7827.55)
- openai (litellm client): 2.54.0
- LLM model: gpt-4.1 (Skyvern key `OPENAI_GPT4_1`)
- DB: in-memory SQLite (`Skyvern.local(use_in_memory_db=True)`) — no Postgres, no Docker

## Run the lab

```bash
# Mock EdgeRouter admin UI on loopback (synthetic, documentation IPs only)
python3 lab/lab_server.py 8099

# Scenario 2 (the multi-step change ticket shown in the video)
export OPENAI_API_KEY=your-key-here
export ENABLE_OPENAI=true
export LLM_KEY=OPENAI_GPT4_1
export PLAYWRIGHT_BROWSERS_PATH=./.pw-browsers
./venv/bin/python lab/agent/run_skyvern.py

# Other scenarios
./venv/bin/python lab/agent/run_scenario.py s1   # read-only interface audit
./venv/bin/python lab/agent/run_scenario.py s3   # three-page change
```

The agent scripts still mention a local artifacts directory; point `PLAYWRIGHT_BROWSERS_PATH` and any artifact paths at a directory you own. After a writing run, compare `lab/state.json` (backend state) with `lab/seed_state.json` (the starting config). Reseed from `seed_state.json` between writing runs.

Captured excerpts: `lab/agent_run_excerpt.log` (scenario 2), `lab/agent_run_s1_excerpt.log`, `lab/agent_run_s3_excerpt.log`.

## Files

- `lab/lab_server.py`: mock router console (stdlib `http.server`). Persists state to `lab/state.json`.
- `lab/seed_state.json`: initial device state
- `lab/state.json`: backend state after the captured writing run
- `lab/agent/run_skyvern.py`: scenario 2 runner (embedded Skyvern, in-memory SQLite, gpt-4.1)
- `lab/agent/run_scenario.py`: scenario 1 and 3 runner
- `lab/INSTALL.md`: original install notes from the recording (paths sanitized)
- `lab/agent_run_*_excerpt.log`: trimmed real agent logs
- `upstream/skyvern/`: copy of the upstream repository (no `.git`) at `beee47a8dda82e2675f148e1e2455124e1f2ba99` (tag v1.0.58)
- Upstream files left out of the copy (too large or dropped):
  - `.gitmodules (submodule list dropped)`
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `tests/unit/test_taskv3_target_label.py`
