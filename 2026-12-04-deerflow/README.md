# DeerFlow (ByteDance) — multi-agent deep-research harness

Companion lab for the Network Technician video: https://youtu.be/wZ7ENnm_RL8

- Upstream project: https://github.com/bytedance/deer-flow
- Upstream source copy: `upstream/deer-flow/` (copied from https://github.com/bytedance/deer-flow at commit `0f270dfc5b21a66f8489ceffd23da658195da226`; local-clone HEAD used in demo)
- Pinned ref: `0f270dfc5b21a66f8489ceffd23da658195da226`

## What the demo does

DeerFlow is an open-source multi-agent deep-research harness from ByteDance. You hand it a question and its lead agent plans the work, searches the public web, and writes a cited report, with no Docker required. In this hands-on demo we run DeerFlow entirely on one machine, using a local sandbox and public web search only, and point it at a real security question: a vendor-neutral comparison of the major OpenSSH vulnerabilities of 2024 and 2025 and how to mitigate them.

Watch the work move through its phases. The lead agent first breaks the question into a to-do list. A research phase runs public web searches against sources like the National Vulnerability Database, the official CVE record, Red Hat's security portal, and vendor threat briefs, then gathers the facts. Then it writes a Markdown report with inline citations. The finished report covers CVE-2024-6387 (nicknamed regreSSHion) and CVE-2025-26466, including affected versions, root cause, impact, and fixes, with every claim linked to a public source.

This is a safe, self-contained lab: a public research topic, run on one machine, grounded in sources the agent actually fetches.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12, `git`, `uv` (for `uv sync`). Node 22 / pnpm only if you want the web UI.
- An LLM API key. Config lives in `backend/config.yaml` (copied from `config.example.yaml`): add a model block under `models:` (we used `name: gpt-4.1`, `use: langchain_openai:ChatOpenAI`, `model: gpt-4.1`, `api_key: $OPENAI_API_KEY`). On this box only `gpt-4.1` / `gpt-4.1-mini` were reachable (`gpt-5-mini` returned empty, `o4-mini` 404'd).
- Set `memory.enabled: false` in config.yaml to avoid an external memory-service egress.
- Docker is OPTIONAL. The default `LocalSandboxProvider` needs no Docker.
- `web_search` uses DuckDuckGo — no API key required.

### Install steps (as used in the demo)

**Install (native, no Docker — what we used)**

```
git clone https://github.com/bytedance/deer-flow.git
cd deer-flow/backend
uv sync                              # builds .venv (Python 3.12)
cp config.example.yaml config.yaml   # add the model block; memory.enabled: false
# put OPENAI_API_KEY in deer-flow/.env (kept out of the repo and recordings)
```

### Versions recorded

- Upstream: `0f270dfc5b21a66f8489ceffd23da658195da226` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.12`, `Node 22`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (headless, lab)**

Drive the lead agent directly instead of the web UI (pattern adapted from `backend/debug.py`):
- Build it with `from deerflow.agents import make_lead_agent` using the config model (`model_name="gpt-4.1"`, `thinking_enabled=True`, `is_plan_mode=True`, a `thread_id`).
- Stream with `agent.astream(state, config, stream_mode=["updates","values"])` and print each node's AIMessage / tool calls to get the plan -> web_search -> write_file -> present_files handoffs.
- A strong prompt forces the workflow: (1) `write_todos` plan, (2) research each item via `web_search` with source URLs (no prior memory), (3) `write_file` the final Markdown report, then `present_files`.
- `present_files` only accepts files under `/mnt/user-data/outputs` (the sandbox output dir). On disk this resolves to `backend/.deer-flow/users/default/threads/<thread_id>/user-data/outputs/<file>`.

**Lab plan (what the video shows — public topic, nothing internal)**

- Topic: a vendor-neutral comparison of major OpenSSH CVEs of 2024-2025 and mitigations.
- The run produces a real cited report (`ssh-cve-report.md`) covering **CVE-2024-6387 ("regreSSHion")** and **CVE-2025-26466**, each with affected versions, root cause, impact, and fixes, citing public sources (NVD, CVE.org, Red Hat, Unit42, Recorded Future, PoC repos).
- No internal hosts, no credentials; all web search is against public pages.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/deer-flow/`: copy of the upstream repository (no `.git`) at `0f270dfc5b21a66f8489ceffd23da658195da226`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `deer-flow/backend/.test_durations`
  - `deer-flow/backend/tests/test_channel_connections_repository.py`
  - `deer-flow/backend/tests/test_channel_credentials_wiring.py`
  - `deer-flow/backend/tests/test_channel_runtime_config_db_store.py`
  - `deer-flow/backend/tests/test_notification_text.py`
  - `deer-flow/backend/tests/test_pii_redaction_middleware.py`
  - `deer-flow/backend/tests/test_skill_manage_tool.py`
  - `deer-flow/backend/tests/test_skill_review_core.py`
  - `deer-flow/backend/tests/test_skills_custom_router.py`
  - `deer-flow/backend/tests/test_skills_installer.py`
  - `deer-flow/backend/tests/test_skillscan_native.py`
  - `deer-flow/backend/tests/test_slack_channel_connections.py`
  - `deer-flow/backend/tests/test_support_bundle.py`
  - `deer-flow/backend/tests/test_user_scoped_skill_storage.py`
