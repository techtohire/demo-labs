# QodeX CLI NetOps Live Lab

A hands-on Network Operations (NetOps) lab demonstrating [QodeX CLI](https://github.com/QodeXcli/QodeX) — an Apache-2.0 Node.js/TypeScript coding agent — running **100% locally** against CPU-only Ollama (`qwen3:8b`, zero cloud API keys) to make scoped, test-verified edits to a pure-Python Cisco IOS security configuration auditor.

All Cisco IOS configuration files in `testdata/` are **100% synthetic local lab fixtures** using RFC 5737 documentation IP ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and fictional device names. No real network devices, credentials, or production configs are used.

---

## What This Lab Demonstrates

1. **Baseline failure (6 of 7 audit rules)**: `lab/auditor/audit.py` intentionally omits rule `#7` (`no-snmpv2c-community`). Running `python3 -m unittest discover -s auditor -v` fails with 4 test failures (7 findings detected instead of 9 across 3 synthetic devices).
2. **GREEN run (scoped edit + automated verification + signed receipt)**: QodeX CLI runs headlessly with `--scope auditor`, `--verify "python3 -m unittest discover -s auditor -v"`, `--rollback-on-fail`, and `--receipt receipts/green.receipt.json`. It implements `no-snmpv2c-community` strictly inside `auditor/audit.py`, passes all 6 unit tests, and emits an HMAC-signed JSON audit receipt (`verdict: "GREEN"`).
3. **Fail-closed rollback run**: QodeX CLI is asked to remove the `# 3. ssh-v2 (high)` check from `auditor/audit.py`. The edit breaks the `--verify` test suite, so QodeX automatically triggers transactional rollback, restores `auditor/audit.py` to its exact pre-run state (`0` bytes diff), exits `1`, and writes a signed receipt (`verdict: "ROLLED-BACK"`).
4. **Offline receipt verification + 1-byte tamper test**: `qodex receipt verify --json` validates both the GREEN and rollback receipts offline (hash chain `INTACT`, HMAC signature `valid`), then rejects a copy of the GREEN receipt with 1 byte flipped (`"auditor"` → `"buditor"`, exit `1`, `overall: "FAIL"`, `signature: "invalid"`).

---

## Pinned Versions Observed

QodeX CLI (`@qodex/cli`) is **not** published on npm (`registry.npmjs.org`) or PyPI yet; it is installed directly from the official GitHub repository (`https://github.com/QodeXcli/QodeX`).

| Component | Exact Observed Version / Identifier |
| --- | --- |
| QodeX CLI (`@qodex/cli`) | `2.40.0` (commit `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`) |
| Node.js | `v22.23.5` |
| Python | `3.12.3` (pure stdlib only; no third-party pip packages) |
| Git | `2.43.0` |
| Ollama | `0.40.21` (bound to `http://127.0.0.1:11434`, CPU-only) |
| Local LLM | `qwen3:8b` (`Q4_K_M`, 8.2B, digest `500a1f067a9f`, 5.2 GB) |

---

## Install & Configuration Steps

### 1. Install QodeX CLI from Official GitHub Repo

You can install Node 22 and QodeX via the upstream installer (`curl -fsSL https://raw.githubusercontent.com/QodeXcli/QodeX/main/install.sh | bash`) or clone and build manually at the pinned commit:

```bash
git clone https://github.com/QodeXcli/QodeX.git ~/qodex-src
cd ~/qodex-src
git checkout 498d4cd444449594c3fc80a6cd9d3b1c1e66094f
git apply /path/to/lab/patches/ollama-think-config.patch
npm install
npm run build
mkdir -p ~/.local/bin
ln -sf ~/qodex-src/bin/qodex.mjs ~/.local/bin/qodex
export PATH="$HOME/.local/bin:$PATH"
qodex --version
```

> **Upstream `install.sh` quirk (disclosed):** Upstream `install.sh` ends with `[ "$DRY_RUN" = "1" ] && info ...`, which returns exit code `1` on a normal (`DRY_RUN=0`) run even when installation succeeds completely. When `npm link` lacks root permissions, it links `qodex` into `~/.local/bin`, so `~/.local/bin` must be on `PATH`.

### 2. Local Patch Disclosure (`lab/patches/ollama-think-config.patch`)

This lab applies a **4-line local patch** across `src/llm/providers/ollama.ts` and `src/llm/router.ts` (`lab/patches/ollama-think-config.patch`):

- **Why**: QodeX's built-in Adaptive Thinking forces `think: true` on iteration 1 of non-trivial tasks. On a CPU-only VM (`qwen3:8b` at ~5 tok/s decode), iteration 1's hidden reasoning monologue stalls for 6+ minutes before emitting the first tool call.
- **What it changes**: Honors an optional `providers.ollama.think: false` boolean in `~/.qodex/config.yaml` (no behavior change when unset), forwarding `think: false` to Ollama's native `/api/chat` endpoint.

### 3. Configure QodeX for Local CPU-Only Ollama

Copy `lab/qodex-config.yaml` to `~/.qodex/config.yaml`:

- `ui.theme: light`
- `providers.ollama.baseUrl: http://127.0.0.1:11434`
- `providers.ollama.keepAlive: "30m"`
- `providers.ollama.think: false`
- `providers.ollama.options.num_ctx: 8192`
- `providers.custom[name=ollama].systemPromptOverride`: concise NetOps Python agent instructions
- `tools.disabled: ["a*".."z*"]`: disables non-core tool groups while QodeX's built-in `NEVER_BLOCK` preserves the 9 core filesystem/shell tools (`shell`, `read_file`, `write_file`, `edit_text`, `edit_symbol`, `multi_edit`, `ls`, `glob`, `grep`)
- `memory.mode: lightweight`, `subagents.mode: off`, `discipline.preflightGate: false`

Together, these settings cut the default `10,055`-token cold prompt (which timed out at Ollama's 5m0s limit on CPU) down to `1,936` input tokens (`1,962` total tokens on the recorded pre-warm run).

---

## How to Run

- **Automated end-to-end demo runner**: `bash lab/run_demo.sh`
  - Initializes a fresh git workspace, copies `testdata/*.cfg` and `lab/auditor/*.py`, runs baseline tests, pre-warms Ollama's KV cache, executes the GREEN run, executes the fail-closed rollback run, and verifies all three receipts (GREEN, rollback, and 1-byte tampered).
- **Automated verification checks**: `bash tests/run_checks.sh`
  - Validates the lab artifacts, fixture integrity, and expected test outcomes.
- **Step-by-step live runbook**: See `lab/ONCAMERA.md` for the exact ordered commands to run interactively.
- **Exact prompts**: See `prompts/PROMPTS.md` for every prompt, CLI flag, timing, and outcome.

---

## Observed Results

All measurements below were observed live on an 8-vCPU, 15 GiB RAM Ubuntu 24.04 VM (CPU-only, no GPU) running Ollama `0.40.21` + `qwen3:8b`.

### Timings & Token Counts

| Stage | Wall Time | Iterations | Tokens | Exit Code | Key Outcome |
| --- | --- | --- | --- | --- | --- |
| Baseline `unittest` | <1s | — | — | `1` | 4 failures (`no-snmpv2c-community` missing; 7 findings instead of 9) |
| Pre-warm (`hi`) | `8.40s` warm (`~83.3s–86.55s` cold) | 1 | `1,962` (`1,936` in / `26` out) | `0` | KV prefix warmed (vs `10,055` tokens / 5m0s timeout unconfigured) |
| GREEN run | `850.29s` | 4 | `8,556` | `0` | `verdict: "GREEN"`, `reverted: false`, 10-line edit strictly inside `auditor/audit.py`, `6/6` tests `OK` |
| Rollback run | `505.36s` | 4 | `6,469` | `1` | `verdict: "ROLLED-BACK"`, `reverted: true`, `1 file(s) restored, 1 txn(s)`, `0` diff bytes, `6/6` tests `OK` |

### CLI & Receipt Verification Exit Codes

| Check | Exit Code | Observed Output |
| --- | --- | --- |
| `python3 -m unittest discover -s auditor -v` (post-GREEN) | `0` | `Ran 6 tests ... OK` |
| `python3 auditor/audit.py testdata` (post-GREEN) | `1` | Expected non-zero on non-compliant devices: `core-sw-01.cfg` (`0`), `edge-rtr-01.cfg` (`5`), `branch-rtr-02.cfg` (`4`) = `9` total findings |
| `python3 -m unittest discover -s auditor -v` (post-rollback) | `0` | `Ran 6 tests ... OK`; `git diff` against pre-rollback `auditor/audit.py` and `testdata/` is `0` bytes |
| `qodex receipt verify --json green.receipt.json` | `0` | `overall: "PASS"`, `chain: "INTACT"`, `signature: "valid"` |
| `qodex receipt verify --json rollback.receipt.json` | `0` | `overall: "PASS"`, `chain: "INTACT"`, `signature: "valid"` |
| `qodex receipt verify --json tampered.receipt.json` | `1` | `overall: "FAIL"`, `signature: "invalid"` (1 byte flipped: `"auditor"` → `"buditor"`) |

---

## Honest Limits & Trade-offs

- **CPU-only `qwen3:8b` latency**: Without a GPU, multi-iteration tool-calling runs take minutes (`850.29s` for the 4-iteration GREEN run, `505.36s` for the 4-iteration rollback run). A GPU or faster inference host would drop these to seconds.
- **Auto-loaded skill overhead**: QodeX auto-loaded `~/.qodex/skills/marketing-copy`, adding ~4.1k tokens on iteration 1 even with `memory.mode: lightweight`.
- **CPU tuning required**: Running on CPU required `num_ctx: 8192`, `tools.disabled` (trimming ~20 tool schemas down to the 9 `NEVER_BLOCK` core tools), disabling preflight/subagents, and the 4-line `providers.ollama.think: false` patch to prevent 5-minute timeouts.
- **Synthetic local HMAC key**: Receipt signing in this lab uses a static local demo key (`QODEX_AUDIT_KEY="demo-netops-audit-key-local-only"`). Production deployments should provision and rotate signing keys through a secrets manager.
- **Optional `ripgrep` (`rg`)**: Not preinstalled on the base VM; QodeX falls back to a slower built-in JavaScript scan.

---

## Repository Layout

- `lab/auditor/` — Pure-Python Cisco IOS security auditor (`audit.py`, `test_audit.py`)
- `lab/patches/ollama-think-config.patch` — 4-line patch honoring `providers.ollama.think: false`
- `lab/qodex-config.yaml` — Light-theme local Ollama configuration
- `lab/run_demo.sh` — End-to-end automated demo runner
- `lab/ONCAMERA.md` — Ordered live runbook
- `lab/versions.txt` — Pinned versions and patch disclosure
- `testdata/` — Synthetic RFC 5737 Cisco IOS fixtures (`core-sw-01.cfg`, `edge-rtr-01.cfg`, `branch-rtr-02.cfg`) and `MANIFEST.md`
- `prompts/PROMPTS.md` — Exact prompts, CLI flags, and observed outcomes
- `tests/run_checks.sh` — Lab verification checks

---

## What Happened On Camera (video recording run)

The video run used the same lab files on a fresh copy of the lab VM. Results differed from the rehearsal above, and the video shows them as they happened:

- **Attempt 1 (prompt `lab/prompts-run/green.txt`)**: verdict `ROLLED-BACK` after 940s. The model's `edit_text` call used an `old_string` without the line's 4 leading spaces and a `new_string` starting with 8 spaces, so the new `if` block landed 12 spaces deep. `test_audit.py` failed to import (`IndentationError: unexpected indent`), `--verify` failed, QodeX restored `auditor/audit.py`, and the model's final reply still claimed success. Raw stream: `evidence/on-camera/attempt1-qodex.ndjson`; viewer output: `evidence/on-camera/attempt1-viewer.log`.
- **Git sandbox note**: QodeX commits each write as a `[qodex] txn N: write ...` commit. After a rollback the working file is restored, so `git status` shows it as modified relative to that transaction commit. Compare against your own baseline commit (`git diff <baseline> -- auditor`) to confirm a byte-for-byte restore (0 bytes on camera).
- **Attempt 2 (clarified prompt `lab/prompts-run/green2.txt`)**: verdict `GREEN` after 991s, 4 iterations, 8,479 tokens, exit 0. Independent checks: 6/6 unit tests OK, auditor reports 0/5/4 findings (9 total). Viewer output: `evidence/on-camera/attempt2-viewer.log`.
- **Receipts**: both on-camera receipts verified offline (`overall: PASS`, chain `INTACT`, signature `valid`); a copy of the attempt-2 receipt with `"scope": "auditor"` changed to `"buditor"` failed (`signature: invalid`, exit 1).
- A deliberate "remove the ssh-v2 check" run was also recorded but cut from the video, because the baseline tests were already failing at that point, so its rollback proves less.

Helper: `lab/qxview.py` turns the QodeX `--json` event stream into a readable live view (`qxview.py LOG.ndjson`), and also prints receipts (`qxview.py receipt FILE`) and the exact edit calls (`qxview.py edits LOG.ndjson`).
