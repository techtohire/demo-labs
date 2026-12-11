# Goose CLI + Local Ollama (`qwen3:8b`) NetOps Subnet Auditor Lab

A live, local-only lab demonstrating [Goose](https://github.com/aaif-goose/goose) — an open-source, extensible AI developer agent — running headlessly against a local Ollama `qwen3:8b` model (no cloud API keys, loopback `127.0.0.1` only) to build, test, and repair a Python IPv4 CIDR overlap and subnet auditor over synthetic RFC 5737 NetOps JSON inventories.

All testing stays inside an isolated Ubuntu 24.04 lab VM. No external targets or real network data are touched.

- **Upstream project**: <https://github.com/aaif-goose/goose>
- **On-camera operator runbook**: [`lab/ONCAMERA.md`](lab/ONCAMERA.md)
- **Verbatim prompts & outcomes**: [`prompts/PROMPTS.md`](prompts/PROMPTS.md)
- **Sanitized raw evidence**: [`evidence/`](evidence/)

---

## Pinned Environment & Versions

Every version below was verified live inside the Ubuntu 24.04 lab VM (see [`evidence/versions.txt`](evidence/versions.txt) and [`lab/versions.env`](lab/versions.env)):

| Component | Pinned Version / Value |
| --- | --- |
| OS | Ubuntu 24.04.5 LTS (kernel `7.0.0-44-generic`) |
| Python | `3.12.3` |
| `bzip2` prerequisite | `1.0.8-5.1ubuntu0.1` (required to unpack `.tar.bz2` release archive) |
| Ollama | `0.40.21` (`http://127.0.0.1:11434`) |
| Local LLM | `qwen3:8b` (`8.2B`, `Q4_K_M`, `5.2 GB`) |
| Model digest | `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41` |
| Goose CLI | `1.61.1` (release tag `v1.61.1`) |
| Thinking mode | `GOOSE_THINKING_EFFORT=none` |

---

## Installation & Configuration (`goose configure`)

### 1. Install `bzip2` and Goose CLI `v1.61.1`

Ubuntu 24.04 minimal desktop does not include `bzip2`, which the official Goose installer requires to extract `goose-x86_64-unknown-linux-gnu.tar.bz2`:

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq bzip2
curl -fsSL https://github.com/aaif-goose/goose/releases/download/stable/download_cli.sh \
  | CONFIGURE=false GOOSE_VERSION=v1.61.1 bash
export PATH="$HOME/.local/bin:$PATH"
goose --version
# 1.61.1
```

### 2. Configure Goose for Local Ollama

Run `goose configure` and select:

1. Share anonymous usage data? -> **No**
2. How would you like to set up your provider? -> **Manual Configuration**
3. Which model provider should we use? -> **Search all providers...** -> `ollama` -> **Ollama**
4. `OLLAMA_HOST` -> `http://127.0.0.1:11434`
5. Configure advanced settings? -> **No**
6. Select a model -> **`qwen3:8b`**
7. Goose mode -> **Auto Mode**

This writes `~/.config/goose/config.yaml` with `OLLAMA_HOST: http://127.0.0.1:11434`, `active_provider: ollama`, `providers.ollama.model: qwen3:8b`, `GOOSE_TELEMETRY_ENABLED: false`, and the built-in `developer` extension enabled (zero cloud API keys). See [`evidence/config_yaml.txt`](evidence/config_yaml.txt) and [`lab/config.yaml.template`](lab/config.yaml.template).

### 3. CPU-Only Speed Tuning

On CPU-only Ollama, default `qwen3:8b` thinking spent **197.19s** on a simple file-write smoke test. Setting `GOOSE_THINKING_EFFORT=none` (which sends `reasoning_effort: "none"` to Ollama's OpenAI-compatible `/v1/chat/completions` endpoint) and scoping headless runs with `--no-profile --with-builtin developer` cut the exact same smoke test to **17.97s** (~11x faster).

---

## How to Run

### Run the End-to-End Demo

From inside the Ubuntu 24.04 lab VM:

```bash
bash lab/run_demo.sh
```

`lab/run_demo.sh` checks prerequisites (`bzip2` and local Ollama `qwen3:8b` on `127.0.0.1:11434`), installs Goose `v1.61.1` if needed, applies `lab/config.yaml.template`, stages the RFC 5737 fixtures from `testdata/`, runs Goose headlessly to build and repair `subnet_auditor.py`, records wall-clock timings, and tests both `inventory_clean.json` and `inventory_risky.json`.

### Run the Live Verification Suite

```bash
bash tests/run_checks.sh
```

`tests/run_checks.sh` validates workspace isolation, pinned Goose and Ollama versions/digests, local-only Goose config (no cloud keys), Python syntax compilation, clean and risky fixture behavior (exit codes and all defect categories), and presence of timing and raw evidence logs.

Observed result in the lab VM (see [`evidence/run_checks.txt`](evidence/run_checks.txt)): **13/13 checks passed, 0 failed**.

---

## Observed Results, Timings & Honest 8B CPU-Only Limits

### Model Call Timings

Every call ran locally on CPU-only Ollama `qwen3:8b` (see [`evidence/timings.txt`](evidence/timings.txt) and [`evidence/smoke_runs.txt`](evidence/smoke_runs.txt)):

| Run | Mode / Purpose | Wall-Clock Time | TTFT | Output Tokens | Outcome |
| --- | --- | --- | --- | --- | --- |
| Smoke test (default) | Default thinking (`write hello.txt`) | **197.19s** | 3.73s | 129 | Passed |
| Smoke test (no-think) | `GOOSE_THINKING_EFFORT=none` (`write hello.txt`) | **17.97s** | 3.64s | 2 | Passed (~11x faster) |
| Build V1 (`Prompt 1`) | Build `subnet_auditor.py` | **219.50s** | 33.44s | 3 | Wrote 69-line script; passed clean, failed risky early |
| Repair Attempt 1 (`Prompt 2`) | Edit without reading file | *(aborted)* | — | — | Stuck in blind `edit` match-failure loop |
| Repair V2 (`Prompt 2b`) | Full-file `write` overwrite | **281.86s** | 40.19s | 3 | Fixed early exit & strict check; added 3 regressions |
| Repair V3 (`Prompt 3`) | Surgical `edit` (3 fixes) | *(intermediate)* | — | — | Fixed `sys.argv[1]` & `IPv4Network`; missed 3rd edit |
| Repair V4 (`Prompt 4`) | Exact 3-hunk `edit` for duplicates | **105.39s** | 13.11s | 94 | All 3 edits applied cleanly; final tests passed |

### The Real Bugs Caught on `inventory_risky.json`

V1 (`evidence/subnet_auditor_v1.py`) passed `testdata/inventory_clean.json` cleanly (`EXIT_CODE=0`), but failed on `testdata/inventory_risky.json` with two real defects (see [`evidence/test_before_repair.txt`](evidence/test_before_repair.txt)):

1. **Early abort on invalid CIDR**: Upon hitting `rsk-007` (`192.0.2.999/24`), V1 printed only `Invalid CIDR: 192.0.2.999/24` and immediately called `sys.exit(1)` inside the parsing loop — hiding all 4 overlapping CIDR pairs and the duplicate `(site, vlan)` entry.
2. **Silent normalization of host-bits-set CIDR**: V1 parsed every entry directly with `ipaddress.IPv4Network(..., strict=False)`, silently masking `rsk-005` (`198.51.100.5/25`) instead of flagging that host bits were set.

### How Goose Repaired It — and Real 8B Quirks Observed

Running an 8.2B quantized model on CPU exposed practical agentic limitations that are worth documenting honestly (full logs in [`evidence/goose_repair_run.txt`](evidence/goose_repair_run.txt)):

- **Blind `edit` without reading**: In Attempt 1 (`Prompt 2`), asking Goose to `edit` without telling it to read the file first caused `qwen3:8b` to guess target snippets (`sys.exit(1)` matched 4 lines; other snippets did not exist) and loop on failed matches.
- **Full-file rewrite regressions**: Switching to a full `write` (`Prompt 2b`, `281.86s`) fixed the early exit and added the `strict=True` -> `strict=False` fallback, but introduced three classic small-model regressions: reading JSON from `sys.stdin` instead of `sys.argv[1]`, misspelling `ipaddress.IPV4Network` (uppercase `V`), and inserting every key into `duplicate_site_vlan` with a broken `len(duplicate_site_vlan) - len(subnets)` count.
- **Targeted `edit` recovery**: Providing exact before/after snippets (`Prompt 3` and `Prompt 4`, `105.39s`) let Goose apply clean surgical edits via the `developer` extension and reach a fully passing script.

### Final Verified Output (`evidence/test_after_repair.txt`)

- **`testdata/inventory_clean.json`** (`EXIT_CODE=0`):
  - `Invalid CIDRs: 0`
  - `Host bits set CIDRs: 0`
  - `Duplicate (site, vlan) pairs: 0`
  - `Overlapping CIDRs: 0`
- **`testdata/inventory_risky.json`** (`EXIT_CODE=1`, no traceback):
  - `Invalid CIDRs: 1` (`rsk-007: 192.0.2.999/24`)
  - `Host bits set CIDRs: 1` (`rsk-005: 198.51.100.5/25 -> 198.51.100.0/25`)
  - `Duplicate (site, vlan) pairs: 1` (`('branch-north', 210)`)
  - `Overlapping CIDRs: 4` (`rsk-001` & `rsk-002`, `rsk-008` & `rsk-009`, `rsk-005` & `rsk-006`, `rsk-003` & `rsk-004`)
  - Control entry `rsk-010` (`203.0.113.192/28`) cleanly ignored.

---

## Repository Layout

- `lab/` — Pinned versions (`versions.env`), Ollama config template (`config.yaml.template`), end-to-end demo script (`run_demo.sh`), and on-camera runbook (`ONCAMERA.md`).
- `testdata/` — Synthetic RFC 5737 NetOps JSON fixtures (`inventory_clean.json`, `inventory_risky.json`) and schema documentation (`README.md`).
- `tests/` — Live verification script (`run_checks.sh`).
- `prompts/` — Verbatim chronological prompt log (`PROMPTS.md`).
- `evidence/` — Sanitized logs, scripts, timings, and verification output from the live VM run.
- `narration.txt` — Spoken walkthrough script grounded strictly in observed lab results.

## On-camera run (2026-12-07, recorded live in a fresh lab VM restored from a clean checkpoint)

The video records a clean install in `~/goose-lab`: bzip2, the official `download_cli.sh` pinned to `v1.61.1`, `lab/config.yaml.template` copied to `~/.config/goose/config.yaml` (non-interactive equivalent of `goose configure`), `GOOSE_THINKING_EFFORT=none`, and `goose run --no-profile --with-builtin developer --no-session --stats`. The three prompts used on camera are in `lab/prompts/` (`build.txt`, `repair.txt`, `fix.txt`). Raw outputs are in `evidence/oncamera/`.

| Step | Real time (`time`) | Result |
| --- | --- | --- |
| Build (`build.txt`, max 5 turns) | 5m44.956s | 84-line script via one `write` call. Crashed on both inventories: `ipaddress.IPNetwork` does not exist (invented API). Also 7 `sys.exit` calls including inside parsing. |
| Full rewrite (`repair.txt`, max 4 turns) | 4m41.077s | 87 lines. Clean file: 9 false duplicate (site, vlan) pairs (both branches add to the duplicate set). Risky file: crash on `ipaddress.IPV4Network` (capital V) in the host-bits fallback. Overlap loop reads a `network` key that is never set, so it could never report an overlap. |
| Targeted edits (`fix.txt`, max 6 turns) | 3m13.837s | 4 `edit` calls: 3 applied; the else-branch edit failed with "Found 2 matches", yet the model replied that all four replacements were applied. Overlaps (4), invalid (1) and host-bits (1) now correct; duplicates still wrong. |
| Human fix | - | One `sed` on line 56 (`duplicate_site_vlan.add` -> `seen_site_vlan.add`). |
| Final tests | - | Clean: all counts 0, exit 0. Risky: 1 invalid (`rsk-007`), 1 host-bits (`rsk-005` -> `198.51.100.0/25`), 1 duplicate (`branch-north`, 210), 4 overlapping pairs, exit 1. |

Takeaways: Goose (install, config, headless limits, exact-match edit tool) worked as designed; the CPU-only 8B model made confident small mistakes, including a false success claim, so tests on clean and risky data plus human review were essential.
