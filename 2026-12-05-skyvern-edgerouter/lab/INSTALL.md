# Install — Skyvern browser-agent demo (lab notes)

Reproduces the exact environment used to capture this demo. Heavy installs can go in a local working directory.
No Docker, no Postgres — Skyvern runs embedded with in-memory SQLite and a local Playwright Chromium.

## Prerequisites
- Linux, no root required
- `uv` 0.13.8 (standalone Python + venv manager)
- An OpenAI API key (gpt-4.1). Set it as an environment variable — NEVER hardcode it.

## Exact commands used
```bash
# 1) Standalone CPython 3.12 (Skyvern requires >=3.11,<3.15)
export UV_PYTHON_INSTALL_DIR=./lab/.uvpython
uv python install 3.12            # -> cpython-3.12.16
uv venv --python 3.12 venv

# 2) Skyvern with the local server extra (brings the embedded engine)
VIRTUAL_ENV=./lab/venv uv pip install "skyvern[server]"   # -> skyvern==1.0.58

# 3) Playwright Chromium (into a local directory for easy cleanup)
export PLAYWRIGHT_BROWSERS_PATH=./lab/.pw-browsers
./venv/bin/python -m playwright install chromium   # Chrome Headless Shell 149.0.7827.55 (build 1228)

# 4) LLM provider via environment variables (placeholder shown; use your own key)
export OPENAI_API_KEY=your-key-here
export ENABLE_OPENAI=true
export LLM_KEY=OPENAI_GPT4_1
```

## Versions captured
- python: 3.12.16 (via uv 0.13.8)
- skyvern: 1.0.58  (pip "skyvern[server]")
- playwright: 1.61.0 | Chromium headless build 1228 (Chrome Headless Shell 149.0.7827.55)
- openai (litellm client): 2.54.0
- LLM model: gpt-4.1 (Skyvern key OPENAI_GPT4_1)
- DB: in-memory SQLite (Skyvern.local(use_in_memory_db=True)) — no Postgres, no Docker

## Run
```bash
# Mock EdgeRouter admin UI on loopback (synthetic, doc IPs only)
python3 lab/lab_server.py 8099
# Skyvern agent drives the browser via the plain-English ticket
./venv/bin/python agent/run_skyvern.py
```

## Notes / shims (disclosed)
- Used Skyvern's supported embedded mode (Skyvern.local, in-memory SQLite). Artifacts (screenshots,
  HTML, LLM req/resp) are written to a temp dir; we copy them out before aclose() for the video.
- LLM provider selected with built-in key OPENAI_GPT4_1 (ENABLE_OPENAI=true) — the standard litellm
  OpenAI path; no code changes to Skyvern.
- The validation-error recovery is genuine agent behavior: the firewall form validates the destination
  against defined address aliases server-side and reveals the valid set only in the error message.

## Scenarios (agent/run_scenario.py)
Three real runs, all against the same loopback lab (reseed between writing runs):
- `s1` BASIC (read-only): log in, read + report the interface table (data_extraction_schema); changes nothing. 3 LLM calls, ~$0.02.
- `s2` MULTI-STEP (agent/run_skyvern.py): add firewall rule + disable eth3 + save/apply + confirm; recovers from real validation errors. 15 steps, 30 LLM calls, ~$0.25.
- `s3` ADVANCED: one ticket -> DROP firewall rule + disable a DHCP scope + disable eth3 + save/apply + confirm (3 change types, 3 pages). 31 steps, 67 LLM calls, ~$0.49.
Run:  `./venv/bin/python agent/run_scenario.py s1`  (or s3);  `./venv/bin/python agent/run_skyvern.py` for s2.
Real token/cost for all three ~ $0.76 (vision tokens dominate; every step sends a screenshot).
