# DOC-foundry Live-Lab Demo (Local Ollama `qwen3:8b`)

A defensive, synthetic-only live-lab demonstration of [DOC-foundry](https://github.com/mjha-arya/DOC-foundry) running completely locally inside an Ubuntu 24.04 lab virtual machine against CPU-only Ollama (`qwen3:8b`) with zero cloud API keys.

## What DOC-foundry Is

[DOC-foundry](https://github.com/mjha-arya/DOC-foundry) is a detection-as-code agent toolkit built on LangGraph and a deterministic Sigma evaluation engine. Given a threat writeup, it runs a Blue-vs-Red self-repair loop:

1. **Analyst (`ingest` / `extract`)** normalizes the threat and extracts detectable behaviors mapped to MITRE ATT&CK.
2. **Blue Detection Engineer (`author`)** produces a Sigma rule grounded in local OSS detection knowledge (SigmaHQ patterns).
3. **Deterministic Evaluator & Mutation Battery** scores the rule against synthetic positive/negative telemetry and a 15-mutation evasion battery (including binary renames).
4. **Red Adversary (`red_team`)** proposes documented attack variants (grounded in LOLBAS / MITRE ATT&CK), which the deterministic engine independently verifies.
5. **Self-Repair Loop** feeds concrete evasion evidence back to Blue until the rule reaches `real-coverage` or hits the round cap.
6. **Kartikeya's Gate** scores deployment risk (`blast_radius × capability_Δ`), binds a SHA-256 content hash to the proof bundle, and blocks unapproved or mismatched-hash deploys.

In this lab, we start from an intentionally brittle Sigma rule for `certutil.exe` remote file downloads (**MITRE ATT&CK T1105**, anchored only on `Image|endswith: '\certutil.exe'`), watch local `qwen3:8b` harden it against renamed-binary evasions (`T1036.003`), verify the hash-bound human approval gate, and run the upstream deterministic evaluation suite.

> **Scope & Safety:** All logs, events, and threat writeups are 100% synthetic (RFC 5737 documentation IP ranges `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` and fake `*.lab.internal` hostnames). Everything runs locally on `127.0.0.1` inside the lab VM. No third-party or public systems are targeted.

---

## Pinned Versions & Disclosed Patch

No PyPI package exists for DOC-foundry, so the lab clones the upstream repository at a pinned commit and installs dependencies from `lab/requirements.lock`.

| Component | Pinned Version |
| --- | --- |
| Upstream repo | `https://github.com/mjha-arya/DOC-foundry.git` |
| Upstream commit | `35c79340005484daf7511f12aa6ff29a65364d72` |
| Python | `3.12.3` |
| Ollama | `0.40.21` (`http://127.0.0.1:11434`, loopback only) |
| Local LLM | `qwen3:8b` (`OLLAMA_THINK=0` / `think=false`) |
| `langgraph` | `1.2.25` |
| `pydantic` | `2.14.4` |
| `PyYAML` | `6.0.4` |
| `fastmcp` | `4.2.7` |
| `anthropic` | `2.17.0` |

Full transitive dependency lockfile: `lab/requirements.lock` (86 pinned packages).

### Disclosed Patch (`lab/patches/ollama-provider.patch`)

Upstream DOC-foundry (`35c7934`) supports cloud providers (Anthropic, Gemini) and offline fixture replay, but does not include a local Ollama backend. We apply a single, disclosed patch (`lab/patches/ollama-provider.patch`) touching `src/providers.py`, `src/agents.py`, and `src/run.py` that adds:

- `OllamaProvider` (`--ollama` CLI flag) calling `http://127.0.0.1:11434/api/chat` via Python stdlib `urllib.request`, with `think: false` support, `FOUNDRY_NO_CACHE=1`, per-call wall-clock timing, and `FOUNDRY_PROMPT_LOG` JSONL recording.
- `FOUNDRY_CORPUS_FILE` and `FOUNDRY_SEED_RULE` hooks so the demo starts from our synthetic telemetry corpus (`lab/fixtures/synthetic_events.json`) and intentionally brittle seed rule (`lab/fixtures/initial_brittle_rule.yml`).
- Tightened Sigma YAML and flat-JSON event formatting instructions for an 8B local model.

No upstream source files are copied or vendored into this repository.

---

## Install & Run End to End

### Automated Full Run (inside the Ubuntu 24.04 lab VM)

From a directory containing this repository's `lab/` and `tests/` folders:

```bash
bash lab/run_demo.sh ~/swarm-doc
```

`lab/run_demo.sh` performs all six stages from a clean `app/` clone:
1. Verifies local Ollama at `http://127.0.0.1:11434` has `qwen3:8b`.
2. Clones `mjha-arya/DOC-foundry` at commit `35c79340005484daf7511f12aa6ff29a65364d72` and applies `lab/patches/ollama-provider.patch`.
3. Creates a Python 3.12 virtualenv and installs `lab/requirements.lock`.
4. Runs the live Blue-vs-Red self-repair loop (`src/run.py --ollama --max-rounds 3`) with `OLLAMA_THINK=0` and `FOUNDRY_NO_CACHE=1`.
5. Runs `lab/verify_gate.py` to compare brittle vs. hardened rules on synthetic events and test Kartikeya's Gate (unapproved, mismatched-hash, and hash-bound human approval).
6. Runs the upstream deterministic eval suite (`src/run.py --evals`).

For the interactive step-by-step operator commands in a fresh `~/doc-lab` directory, see `lab/ONCAMERA.md`.

### Verification Suite

```bash
bash tests/run_checks.sh ~/swarm-doc
```

---

## Observed Results

All results below are taken directly from `evidence/` produced by the live run inside the Ubuntu 24.04 lab VM.

### 1. Local CPU-Only `qwen3:8b` Per-Call Timings (`evidence/timings.json`)

Every call ran uncached (`cached=false`) against local Ollama `qwen3:8b` (`think=false`) on CPU:

| # | Call Tag | Model | `think` | Elapsed (s) | Output Chars |
| --- | --- | --- | --- | ---: | ---: |
| 1 | `ingest` | `qwen3:8b` | `false` | `48.079` | 898 |
| 2 | `extract` | `qwen3:8b` | `false` | `57.690` | 1,265 |
| 3 | `red_team_r1` | `qwen3:8b` | `false` | `65.542` | 921 |
| 4 | `author_r2` | `qwen3:8b` | `false` | `20.212` | 340 |
| 5 | `red_team_r2` | `qwen3:8b` | `false` | `83.870` | 1,250 |
| **Total** | **5 LLM calls** | — | — | **`275.393` s** | **4,674** |

- **Total pipeline wall time:** `278` seconds (~4 minutes 38 seconds).

### 2. Blue-vs-Red Self-Repair Convergence (`evidence/demo_run.log`, `evidence/rule.diff`)

| Round | Rule | Baseline (`pos` / `FP`) | Mutation Battery Evaded | Red-Team Verified Evasions | Verdict |
| --- | --- | --- | --- | --- | --- |
| Round 1 | `certutil-urlcache-download-v1` (brittle seed) | `TP=3/3`, `FP=0/4` | `3/15` (`0.2`, 1 high-sev) | `0/0` (adversary declined) | `brittle` → repair |
| Round 2 | `Certutil Download Activity via Renamed Binary (T1105)` | `TP=3/3`, `FP=0/4` | `0/15` (`0.0`, 0 high-sev) | `0/2` (2 discarded) | `real-coverage` → converged |

In Round 2, local `qwen3:8b` replaced the brittle `Image|endswith: '\certutil.exe'` selection with `OriginalFileName|startswith: 'CertUtil.exe'` combined with download flags (`-urlcache`, `-split`, `-verifyctl`, `-f`).

### 3. Brittle vs. Hardened Rule on Synthetic Events (`evidence/approval_gate.log`)

- **Brittle rule (`certutil-urlcache-download-v1`):** `3/3` baseline positives caught, `0/4` benign false positives, **`0/2`** renamed-binary attacks caught.
- **Hardened rule (`Certutil Download Activity via Renamed Binary (T1105)`):** `3/3` baseline positives caught, `0/4` benign false positives, **`2/2`** renamed-binary attacks caught (`\Users\Public\update-helper.exe` and `\Users\Public\util-copy.exe`).

### 4. Kartikeya's Deployment Approval Gate (`evidence/approval_gate.log`, `evidence/deploy-record.json`)

- **Bundle content hash:** `sha256:2548dbf4e5d0237b61a1aebd47b7f75c528703df9f10e7c350ba3c105f4088b7`
- **Gate calculation:** `blast_radius = 0.1793 × capability_Δ = 0.7 = 0.1255` → **`HUMAN_REQUIRED`** (`requires_human = True`)
- **Unapproved deploy attempt:** `REFUSED` (`EgressDenied` — authoring agent cannot mint a human approval token).
- **Mismatched-hash approval token:** `REFUSED`.
- **Hash-bound human approval (`approver=soc-lead`):** `ACCEPTED` and written to `deploy-record.json`.

### 5. Deterministic Evals & Verification Checks (`evidence/evals.log`, `evidence/checks_output.txt`)

- **Upstream deterministic evals (`src/run.py --evals`):** `Ran 40 tests in 0.575s` — `OK` (`0.609s` during `run_checks.sh` re-run).
- **Lab verification suite (`tests/run_checks.sh`):** **9/9 checks passed**.

---

## Observed Limits & Trade-Offs

1. **CPU-only inference latency:** Running `qwen3:8b` on CPU took `275.393` seconds across 5 calls (`20.2s` to `83.9s` per call). Without a GPU, interactive multi-round iteration is noticeably slow unless response caching is left enabled.
2. **Small model + `think=false` trade-offs:** Disabling thinking kept latency under 5 minutes, but `qwen3:8b` showed clear 8B-class limits:
   - In `red_team_r1`, the model emitted a malformed JSON closing bracket (`]` instead of `}` on item 2), causing the parser to discard the response (`0` committed attacks). The deterministic mechanical mutation battery (`3/15` evaded) is what reliably caught the rename gap and triggered Round 2.
   - In `red_team_r2`, both proposed attack events still used `Image: "certutil.exe"` rather than a renamed path on disk, so both were caught by the repaired rule.
   - In `author_r2`, the model set `logsource: category: file` (inherited from its own `extract` step) and included `-f` and `-split` alongside `-urlcache` and `-verifyctl`. While that passed all synthetic checks with `0/4` false positives, a human detection engineer reviewing the rule at the approval gate would tighten `logsource` back to `process_creation` and narrow the flag list before shipping to production.
3. **Offline deploy seam:** DOC-foundry's egress gate writes a local `deploy-record.json` artifact rather than pushing directly to a SIEM. A production deployment requires wiring a real SIEM connector at that seam.
4. **Synthetic-only scope:** All telemetry in this lab is synthetic process-creation JSON. Real enterprise endpoints carry noisier command lines, proxy arguments, and legitimate certificate management traffic that must be validated in a staging SIEM before enforcement.

---

## Repository Layout

- `lab/` — `run_demo.sh`, `ONCAMERA.md`, `requirements.lock`, `verify_gate.py`, `patches/ollama-provider.patch`, and `fixtures/` (synthetic threat writeup, brittle seed rule, synthetic events, scenario JSON).
- `tests/` — `run_checks.sh` (9 automated assertions against the live run and environment).
- `evidence/` — Sanitized raw outputs, timings, prompts log, rule diff, proof bundle, and eval logs from the live VM run.
- `prompts/PROMPTS.md` — Exact system and user prompts sent to local `qwen3:8b` in execution order.
- `narration.txt` — Spoken walkthrough script grounded exclusively in observed results.

## On-camera run (2026-12-07, recorded live in a fresh lab VM restored from a clean checkpoint)

The video records a clean install in `~/doc-lab` following `lab/ONCAMERA.md`, with two on-camera differences: `python3.12-venv` is installed from apt first (a fresh Ubuntu 24.04 VM has no venv pip bootstrap), and the patch is applied from an LF copy of `lab/patches/ollama-provider.patch`. Raw outputs from that run are in `evidence/oncamera/`.

| Step | Real time | Result |
| --- | --- | --- |
| Whole loop (`time`) | 6m27.6s | Converged in 2 rounds |
| `ingest` / `extract` | 73.6 s / 68.1 s | T1105, 2 detectable behaviors |
| `red_team_r1` | 82.8 s | Red agent committed 0 attacks (declined); the battery evidence (3/15 mutations evaded) drove the repair |
| `author_r2` | 74.6 s | Rule rewritten around `OriginalFileName` |
| `red_team_r2` | 85.8 s | 2 proposals, both discarded by the engine (0 verified evasions) |
| Gate | - | blast 0.1793 x capability delta 0.7 = 0.1255 -> `HUMAN_REQUIRED`; unapproved deploy refused |
| `lab/verify_gate.py` | seconds | brittle 3/3 positives, 0/4 FP, 0/2 renamed; hardened 3/3, 0/4, 2/2; no-token deploy refused, wrong-hash token refused, `soc-lead` token bound to the bundle hash accepted |
| `src/run.py --evals` | 0.6 s | 40 tests OK |

What we observed in the repaired rule (`evidence/oncamera/rule.yml`, `rule.diff`):
- Good: it anchors on `OriginalFileName` (PE header), which survives renaming and closed all three battery evasions.
- `logsource` changed from `process_creation`/`windows` to `category: file`, which is wrong for these events and would break SIEM conversion.
- `id`, `description`, `references`, `falsepositives` and ATT&CK `tags` were dropped.
- `-split` and `-f` were added to the download flags. `lab/fp_probe.py` (ours) shows the rule fires on two benign commands that were not in the corpus: `certutil.exe -f -decode ...` and `certutil.exe -split -dump ...` (`evidence/oncamera/fp_probe_output.txt`).
- The report's verdict text says "Validated first-version detection" although the converged rule is the round 2 rewrite; the numbers are correct.
- The approval gate proves who approved which exact bundle hash; it does not judge rule quality, so the human review is the real control.
