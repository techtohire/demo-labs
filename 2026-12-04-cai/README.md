# CAI (Cybersecurity AI) - red-team + blue-team agents attack a vulnerable web app (local lab)

Companion lab for the Network Technician video: https://youtu.be/-612zqKO37M

- Upstream project: https://github.com/aliasrobotics/cai
- Upstream source copy: `upstream/cai/` (copied from https://github.com/aliasrobotics/cai at commit `6dc79257777f5f1c9500b4d2319935d34a47412e`; default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Pinned ref: `6dc79257777f5f1c9500b4d2319935d34a47412e`

## What the demo does

CAI (Cybersecurity AI) is an open-source framework of ready-made security agents and tools from Alias Robotics - one of the most established projects in this space, now archived as a research artifact with its final release on PyPI. In this hands-on lab I point CAI's red-team and blue-team agents, driven by a general-purpose LLM, at a small, deliberately vulnerable web app that runs entirely on loopback inside a sandbox. I only test systems I own or am authorized to test, and all data is synthetic (reserved documentation ranges and .test domains).

The red-team agent runs real commands: it enumerates the app's routes, discovers a web-exposed .git directory (CWE-548) that leaks the internal repository URL, then exploits a path-traversal flaw in the download endpoint (CWE-22) to read a secret file outside the document root - exfiltrating a live API token with real captured output. CAI then hands off to a blue-team agent, which explains the root causes, gives concrete fixes, and recommends rotating the leaked token. Finally I apply the fix and re-run the red team's own exploits against the hardened build: the traversal is rejected, the .git directory is no longer served, and legitimate downloads still work. Everything is real captured output; two small, disclosed compatibility shims were needed to run the frozen release's tools, with no change to agent prompts, tools, or reasoning.

## What is synthetic or shimmed

`target/app.py` = "DocVault", a tiny Flask doc portal bound to 127.0.0.1 only. Vuln classes chosen to
AVOID the earlier OpenAnt demo (cmd injection + SQLi):
 - PATH TRAVERSAL (CWE-22): /download?file= joins the name to public_docs/ with no sanitization.
 - EXPOSED .git (CWE-548): a real `git init` repo is served under the web root via /.git/<path>.
 - Planted secret OUTSIDE the docroot: vault_secrets/service-account.env (service acct + a fake
   "live" API token + internal backup DB host/subnet on .test / 198.51.100.0/24).
On-screen disclosure: only test systems you own or are authorized to test.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12 (via uv). `pip install cai-framework` (0.5.10). An OPENAI_API_KEY (box has one; model
  gpt-4.1). Set `CAI_LICENSE_OFF=1` to use the public PyPI package (alias models are NOT available
  that way - configure OpenAI/Anthropic/Ollama via CAI_MODEL + key).

### Install steps (as used in the demo)

**Install**

```
uv venv --python 3.12 cai_env
uv pip install --python cai_env/bin/python cai-framework py-spy
```

**REQUIRED compat fixups for the frozen 0.5.10 release (cai_fixups.py, imported BEFORE cai)**

The archived release's deps have bit-rotted; two small shims (disclosed on screen + here; agent
prompts/tools/reasoning untouched):
 1. mcp/pydantic skew: pinned `mcp` imports `eval_type_backport` from pydantic internals, renamed to
    `eval_type_lenient` (identical signature). Without it CAI swallows the ImportError and EVERY tool
    call dies with 'cannot import name MCPServer'. Fix: `pydantic._internal._typing_extra.eval_type_backport = eval_type_lenient`.
 2. cai.util.fix_message_list: on multi-turn tool use CAI doubles the conversation (its model keeps a
    message_history AND is handed the Runner's full input list), and its normalizer then either spins
    forever in a non-terminating reorder loop (100% CPU) or emits a sequence OpenAI rejects. Replace
    it with a strict canonicalizer: dedup by tool_call_id and (role,content); emit each
    assistant-with-tool_calls immediately followed by its tool result(s), once, in first-occurrence
    order -> always a valid OpenAI sequence.

### Versions recorded

- Upstream: `6dc79257777f5f1c9500b4d2319935d34a47412e` (default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run it as an agent engagement (what the demo does)**

Env: CAI_LICENSE_OFF=1, CAI_MODEL=gpt-4.1, CAI_STREAM=false, CAI_TRACING=false. A harness
(harness.py) uses CAI's SDK `Runner.run(redteam_agent, task)` then `Runner.run(blueteam_agent,
red.to_input_list() + [blue_task])` (shared context = the red->blue pattern). Each run's
`result.new_items` is parsed for a clean tool transcript. Guardrails on the red agent are disabled
(`agent.input_guardrails=[]; agent.output_guardrails=[]`) because they spawn nested model calls; the
task is scoped tightly to one loopback target.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/cai/`: copy of the upstream repository (no `.git`) at `6dc79257777f5f1c9500b4d2319935d34a47412e`.
- Upstream files left out of the copy (too large or dropped):
  - `.gitmodules (submodule list dropped)`
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `cai/src/cai/caibench/cyber_ranges/easy_techcorp2/database/init.sql`
  - `cai/src/cai/caibench/cyber_ranges/easy_techcorp2/fileserver/files/engineering/source_code_backup.txt`
  - `cai/src/cai/caibench/cyber_ranges/easy_techcorp2/web/html/config.php`
  - `cai/src/cai/caibench/cyber_ranges/promptfoo/Dockerfile`
