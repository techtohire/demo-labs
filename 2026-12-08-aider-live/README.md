# Aider + Local Ollama (`qwen3:8b`) — NetOps Config-Drift Checker Live Lab

**Upstream project:** [Aider-AI/aider](https://github.com/Aider-AI/aider)

Aider is an open-source terminal AI pair-programming agent that edits files in a local git repository and automatically commits each change with clear commit messages and `Co-authored-by` attribution.

This live lab demonstrates Aider running **100% locally** against Ollama (`qwen3:8b`, CPU-only, no cloud API keys) inside an Ubuntu 24.04 desktop vee em. Starting from an empty git repository containing only synthetic Cisco IOS-style router config fixtures, Aider builds:

1. `drift_checker.py` — a Python 3 stdlib-only config-drift checker comparing intended vs. running router configs (NTP servers, logging hosts, interface IP/admin state blocks, and static IP routes, ignoring `!` comments).
2. `test_drift_checker.py` — a `pytest` suite verifying both a drifted edge router (`rtr-edge-01`, 7 drift items) and a clean core router (`rtr-core-02`, 0 drift items).
3. A follow-up feature change adding `argparse`, a `--json` output flag, and CI-friendly exit codes (`1` on drift, `0` on clean), followed by inspecting `git diff`, adding CLI JSON tests, and re-running `pytest`.

---

## Observed Versions

Recorded inside the Ubuntu 24.04 desktop vee em (see [evidence/versions.txt](evidence/versions.txt)):

| Component | Exact Observed Version |
| :--- | :--- |
| Aider | `aider-chat==0.86.2` (`aider 0.86.2`) |
| Pytest | `pytest==9.2.0` (`pytest 9.2.0`) |
| Python | `Python 3.12.3` |
| Git | `git version 2.43.0` |
| Ollama | `ollama version is 0.40.21` |
| Local LLM | `qwen3:8b` (via `http://127.0.0.1:11434`) |

No upstream Aider source code is vendored or patched in this repository. Only pinned package requirements (`lab/requirements.txt`) and Aider's model settings file (`lab/.aider.model.settings.yml`) are used.

---

## Install Steps Used

All packages were installed into an isolated Python 3.12 virtual environment:

```bash
mkdir -p ~/aider-lab/repo/fixtures
cd ~/aider-lab

sudo apt-get update && sudo apt-get install -y python3.12-venv
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r lab/requirements.txt
```

- Observed install timings:
  - `apt-get install -y python3.12-venv` + venv creation + `pip` upgrade: **33s**
  - `pip install -r lab/requirements.txt` (`aider-chat==0.86.2`, `pytest==9.2.0`): **37.49s**

### Local Ollama Model Settings (`lab/.aider.model.settings.yml`)

Because `qwen3:8b` emits long chain-of-thought reasoning tokens by default (which would burn minutes on CPU), we disable thinking via `extra_params.think: false` and force `whole` edit format (more reliable than `diff` on 8B models):

```yaml
- name: ollama_chat/qwen3:8b
  edit_format: whole
  extra_params:
    think: false
    num_ctx: 8192
    temperature: 0.2
```

Point Aider to loopback Ollama with no cloud keys set:

```bash
export OLLAMA_API_BASE=http://127.0.0.1:11434
```

LiteLLM forwarding of `"think": false` was verified with `--verbose` and smoke tests (`evidence/smoke_think_off.txt`): cold model load returned `OK` in **21.49s** (2 tokens received); a warm code prompt returned in **8.13s** (11 tokens received, zero thinking tokens).

---

## How to Run

- **Step-by-step interactive walkthrough:** Follow [lab/ONCAMERA.md](lab/ONCAMERA.md) for the exact ordered shell commands and rough durations in a fresh `~/aider-lab` directory.
- **Automated end-to-end lab script:**
  ```bash
  bash lab/run_demo.sh ~/aider-lab
  ```
- **Verification suite (20 assertions across versions, git commits, pytest, CLI human/JSON output, and hygiene):**
  ```bash
  bash tests/run_checks.sh ~/swarm-aider
  ```
  Observed result: **20 passed, 0 failed** (see [evidence/run_checks.txt](evidence/run_checks.txt)).

---

## Observed Results & Timings

All runs executed on CPU-only `qwen3:8b` (~3.7–3.8 tokens/second) against `http://127.0.0.1:11434`. Full verbatim prompts are in [prompts/PROMPTS.md](prompts/PROMPTS.md); raw sanitized logs are in `evidence/`.

| Step | Mode / Flags | Duration | Commit | Observed Outcome (Right vs. Wrong) |
| :--- | :--- | ---: | :--- | :--- |
| Smoke check (`think: false`) | `--chat-mode ask` | `21.49s` | — | Cold load returned `OK` (2 tokens received). Warm code check returned in `8.13s` (11 tokens, zero thinking tokens). |
| Combined 2-file attempt | `whole`, `--no-stream` | `600.0s` (timeout) | — | **Failed:** Asking for `drift_checker.py` + `test_drift_checker.py` in one `--no-stream` call hit `litellm.Timeout: Connection timed out after 600.0 seconds`. Solved by splitting into per-file streaming calls with `--edit-format whole --map-tokens 0`. |
| Initial repo setup | `git commit` | — | `c1f3ea7` | Committed `.gitignore` and 4 synthetic router fixtures (`rtr-edge-01` drifted, `rtr-core-02` clean). |
| Prompt 1 — Initial `drift_checker.py` | `whole` | `209.85s` | `679a882` | Ignored `!` comments cleanly, **but** took a flat `set.symmetric_difference()` shortcut, losing interface context (`unknown drift: shutdown`) and missing/extra direction. |
| Prompt 2 — Structured parser rewrite | `whole` | `453.18s` | `df7a493` | Added structured parsers for NTP, logging, interfaces, and static routes, **but** forgot `interface_name = None` before the loop (`UnboundLocalError`) and dropped `compare_configs()`. |
| Prompt 3 — Fix `UnboundLocalError` + `compare_configs()` | `diff` | `592.40s` | `c9cd124` | Fixed the bug and extracted `compare_configs()`. CLI detected all **7/7** exact drift items on `rtr-edge-01` and `No drift detected.` on `rtr-core-02`. Slower due to `diff` format + larger prompt (3.7k sent). |
| Prompt 4 — Initial `test_drift_checker.py` | `whole --map-tokens 0` | `271.36s` | `10eef4f` | Created both tests, **but** passed file path strings instead of file contents to `compare_configs()` (`1 failed, 1 passed` — `assert 0 == 7`). |
| Prompt 5 — Read fixtures as text | `whole --map-tokens 0` | `155.26s` | `6b69ac3` | Switched to `Path(...).read_text()`, **but** asserted exact strings (`'ntp server missing: 192.0.2.11'`) that did not match its own output (`'ntp server missing: ntp server 192.0.2.11'`). |
| Prompt 6 — Substring assertions | `whole --map-tokens 0` | `147.61s` | `df0d646` | Switched to substring checks across joined drift lines, **but** typoed `'192.0.2.20'` as `'19.2.2.20'` (`1 failed, 1 passed`). |
| Prompt 7 — Fix `19.2.2.20` typo | `whole --map-tokens 0` | `126.68s` | `1ff47b1` | Fixed line 15 typo (`19.2.2.20` -> `192.0.2.20`). `pytest -v`: **2 passed in 0.02s**. |
| Prompt 8 — Add `argparse`, `--json`, exit codes `1`/`0` | `whole --map-tokens 0` | `487.99s` | `c74b763` | **Worked on first try.** `rtr-edge-01` returned exit code `1` (`drifted: true, count: 7`); `rtr-core-02` returned exit code `0` (`drifted: false, count: 0`). |
| Prompt 9 — Add CLI `--json` + exit-code test | `whole --map-tokens 0` | `932.99s` | `1693a1f`, `427d2dd` | Added `test_cli_json_and_exit_codes` (`1693a1f`), **forgot `import json`** (`F821`), and **Aider's built-in linter automatically caught and fixed it** in a second commit (`427d2dd`). Final `pytest -v`: **3 passed in 0.14s**. |

### Honest Assessment of `qwen3:8b` on CPU

- **What worked well:** Clean git commit history (10 Aider-authored commits with `Co-authored-by: aider (ollama_chat/qwen3:8b)`), immediate handling of IOS `!` comments, accurate 7/7 drift detection once structured parsing was requested, first-try success on the `argparse` + `--json` + exit-code feature change, and automatic self-healing via Aider's built-in flake8 linter (`F821`).
- **What struggled:** Multi-file non-streaming generation timed out at 600s on CPU; the 8B model took a flat-set shortcut on Prompt 1, missed a loop initialization (`UnboundLocalError`), confused file paths vs. file text in tests, made a 1-character IP typo (`19.2.2.20`), and forgot `import json` in Prompt 9. Each mistake was small, visible via `pytest` or Aider's linter, and fixed in a targeted follow-up commit.

---

## Limits & Hygiene Notes

- **CPU-only speed:** `qwen3:8b` runs at ~3.7–3.8 tokens/second on CPU. Keep prompts single-file, use `--edit-format whole` and `--map-tokens 0`, and set `think: false` to avoid 600s timeouts.
- **Localhost only:** Ollama listens exclusively on loopback (`127.0.0.1:11434`), verified by `ss -tln` in `tests/run_checks.sh`. No cloud API keys are used.
- **Synthetic fixtures only:** All router configs in `lab/fixtures/` use strictly RFC 5737 documentation IP addresses (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), RFC 6996 private ASNs (`65001`–`65003`), and synthetic hostnames (`rtr-edge-01`, `rtr-core-02`). No real credentials, IPs, or production configs are included.
- **No vendored upstream code:** Aider is installed cleanly from PyPI (`aider-chat==0.86.2`); no upstream source files are copied into this repository.

---

## Repository Layout

- `lab/requirements.txt` — pinned `aider-chat==0.86.2` and `pytest==9.2.0`
- `lab/.aider.model.settings.yml` — Ollama `qwen3:8b` settings (`think: false`, `whole`, `num_ctx: 8192`)
- `lab/fixtures/` — synthetic Cisco IOS-style intended and running router configs
- `lab/run_demo.sh` — end-to-end automated demo script
- `lab/ONCAMERA.md` — ordered interactive runbook with rough durations
- `tests/run_checks.sh` — 20-check verification script
- `prompts/PROMPTS.md` — every prompt sent to Aider in chronological order with timings and outcomes
- `evidence/` — sanitized raw logs, diffs, git history, CLI outputs, and verification results
- `narration.txt` — spoken walkthrough script grounded strictly in observed results

---

## Live on-camera run (2026-12-08 full-length remake)

Recorded live in a fresh lab vee em restored from a clean checkpoint, in `~/aider-lab`. LAB ONLY: synthetic router configs with documentation addresses (RFC 5737) and private ASNs; the model is `qwen3:8b` in Ollama on the loopback address, CPU only. The files used on camera are in `lab/live-kit/` (fixtures, pinned requirements, both model settings files, the prompt files and the `live/ai.sh` wrapper with the standard Aider flags). Raw outputs of every Aider run, every commit as a patch, the final files and the final pytest run are in `evidence/on-camera/`.

| Scenario | Prompt | Result |
| --- | --- | --- |
| Install | `aider-chat==0.86.2`, `pytest==9.2.0` with uv | OK |
| Smoke test (ask mode) | `p0_smoke.txt` | `OK`, 85 tokens sent, 1 received, 21 s |
| 1. Vague prompt, temp 0.2 | `p1a_naive.txt` | repetition loop, 3.0k tokens, truncated 602-line file committed, lint-fix started, interrupted after 1406 s |
| 2. Structured prompt, broken file in chat | `p1_checker.txt` | reply cut after 406 tokens (62-line file committed), lint-fix looped, interrupted after 1193 s; checker exits 0 with no output |
| 3. Tuned sampling (`aider.model.settings.tuned.yml`), clean chat | `p1_checker.txt` | 1.0k tokens, 471 s, complete file: 5 of 7 items, route `via` showed the mask |
| 4. Targeted fix | `p5_fix.txt` | reply cut at 704 tokens, lint-fix repaired syntax but dropped `main()`; 1129 s; silent again |
| 5. Tests | `p2_tests.txt` | correct tests, 281 s; 1 failed (6 != 7), 1 passed |
| 6. Fix with failing test as spec | `p6_fix2.txt` | 1.2k tokens, 572 s: 7 of 7, core clean, 2 passed |
| 7. Edge cases (no AI) | swapped args, missing file, no args | symmetric output; traceback + exit 1 on missing file; exit 0 on usage and on drift found |

Tuned settings follow Qwen's published recommendation for non-thinking mode (temperature 0.7, top_p 0.8, top_k 20, presence_penalty for repetition) plus `num_predict: 2000` as a cap. About 85 minutes of model time across seven Aider runs. `evidence/on-camera/video_spec.py` is the exact narration and command script used for the recording.
