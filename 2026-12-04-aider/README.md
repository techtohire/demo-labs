# Aider - terminal coding agent builds a config-drift checker (local lab)

Companion lab for the Network Technician video: https://youtu.be/FM_-r3auAow

- Upstream project: https://github.com/Aider-AI/aider
- Upstream source copy: `upstream/aider/` (copied from https://github.com/Aider-AI/aider at commit `253f0368b873ba30d8ee26e463718f0c03614ddf`; tag v0.86.2)
- Pinned ref: `253f0368b873ba30d8ee26e463718f0c03614ddf`

## What the demo does

In this hands-on demo I put Aider, a popular open-source terminal coding agent, to work on a real network-engineering task. Starting from an empty folder, the agent builds a small Python config-drift checker that compares an intended router configuration against the running one, plus a full pytest suite. It commits each change to git, runs the tests, and reports four passing tests on the first build.

Then I run the finished tool on a pair of synthetic router configs and a genuine bug shows up: it catches the interface changes but misses a removed logging line and an extra access-list entry. So I ask the agent to add a test that reproduces the bug. The test fails, as expected, and then I hand the failure back to Aider and watch it rewrite its own parser until all six tests pass. The fixed tool now catches every drift and exits non-zero, so it can fail a CI pipeline.

Everything runs locally against synthetic configuration files. No production devices, no Docker, and the model is a standard hosted model wired in through Aider's config. Only real, captured output is shown on screen.

## What is synthetic or shimmed

- Empty folder + two Cisco-style configs: `intended-edge-rtr1.conf`, `running-edge-rtr1.conf`.
- RFC5737 addresses only: Gi0/0 ip 192.0.2.1 vs 192.0.2.5; Gi0/1 "no shutdown" vs "shutdown";
  running has an EXTRA `permit tcp any host 198.51.100.11 eq 8080`; intended has
  `logging host 203.0.113.50` that running is MISSING; `ntp server 203.0.113.123` unchanged.
- Spec: `compare_configs(intended, running) -> {missing, extra, changed}` + CLI + pytest suite
  (identical / missing / extra / interface IP change / admin-state flip).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12 (NOT 3.13: pip builds of aider's deps - numpy etc. - fail on 3.13 with
  "pkgutil has no attribute ImpImporter"). Use `uv` to get a prebuilt 3.12 + manylinux wheels.
- `uv` (0.13.x). Install aider as a tool:  `uv tool install --python 3.12 aider-chat`
  (the aider-chat PyPI package; the `aider` binary lands in the uv tools bin dir).
- An OpenAI-style API key in the environment (OPENAI_API_KEY). Here we reused your machine's
  existing LiteLLM proxy / OPENAI_API_KEY; any OpenAI-compatible endpoint works.
- git installed; a git repo (aider auto-inits one and commits each edit).

### Install steps (as used in the demo)

**Install steps (what worked)**

1. `uv tool install --python 3.12 aider-chat`  -> aider 0.86.2
2. `mkdir project && cd project && git init`
3. Drop in the two synthetic configs + a short spec of the tool + tests to build.

### Versions recorded

- Upstream: `253f0368b873ba30d8ee26e463718f0c03614ddf` (tag v0.86.2)
- Python / Node / tool versions mentioned in the notes: `Python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run steps**

- Build:  `aider --model openai/gpt-4.1 --yes-always --no-check-update --no-show-release-notes \
    --no-analytics --no-show-model-warnings --auto-test --test-cmd "<venv>/bin/python -m pytest -q" \
    --message-file spec.txt driftcheck.py test_driftcheck.py`
- Add a test / fix a bug: re-run with `--message "<instruction>"` and the file(s) in the chat.
  With `--auto-test` + `--test-cmd`, aider runs pytest after its edit and iterates on failures.
- Each accepted edit is auto-committed to git; aider prints SEARCH/REPLACE diffs.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/aider/`: copy of the upstream repository (no `.git`) at `253f0368b873ba30d8ee26e463718f0c03614ddf`.
