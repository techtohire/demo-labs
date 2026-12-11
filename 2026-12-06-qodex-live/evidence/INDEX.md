# QodeX Live Demo — Observed Evidence Index

This directory contains the raw outputs collected from the live end-to-end QodeX CLI (`@qodex/cli` v2.40.0) NetOps coding-agent demo run against local CPU-only Ollama (`qwen3:8b`).

## Redaction & Hygiene Note

- All occurrences of the guest home directory path have been replaced with `<HOME>` across logs, NDJSON transcripts, and receipt JSON files.
- **Receipt HMAC note:** `green.receipt.json`, `rollback.receipt.json`, and `tampered.receipt.json` had their `cwd` and file path fields redacted to `<HOME>` while preserving valid JSON structure. Because QodeX signs receipts with `sha256-chain+hmac-sha256` over the original payload bytes, re-running `qodex receipt verify` on the redacted copies will fail HMAC verification; the authentic pre-redaction verification results executed inside the live lab are recorded in `03-verify-green.json`, `03-verify-rollback.json`, and `03-verify-tampered.json`.
- All device names (`core-sw-01`, `edge-rtr-01`, `branch-rtr-02`) are synthetic test fixtures.

## File Inventory

| File | What It Proves |
| --- | --- |
| `versions.txt` | Exact pinned tool versions observed in the live lab (`qodex 2.40.0` @ `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`, `node v22.23.5`, `python3 3.12.3`, `git 2.43.0`, `ollama 0.40.21`, `qwen3:8b` digest `500a1f067a9f`). |
| `timings.txt` | Observed wall-clock durations for CPU-only `qwen3:8b`: KV pre-warm (`8.40s`), GREEN scoped run (`850.29s`), and fail-closed rollback run (`505.36s`). |
| `summary.json` | Machine-readable run summary: model, exact GREEN and rollback prompts, timings, all 10 step exit codes, `rollback_diff_bytes: 0`, and `outside_scope_files: ""`. |
| `00-baseline-tests.log` | Baseline `unittest` run before QodeX edits: exit code `1` with 4 failures because rule `#7 no-snmpv2c-community` is unimplemented (7 findings instead of 9). |
| `00-prewarm.ndjson` | NDJSON event stream from the `hi` pre-warm call (`exit 0`, `8.40s` warm KV cache) confirming local Ollama connectivity with zero cloud keys. |
| `01-green-qodex.ndjson` | Full NDJSON event stream of the GREEN QodeX run (`exit 0`, 4 iterations, `8,556` tokens, `$0` cost, `verdict: "GREEN"`, `reverted: false`). |
| `01-green.diff` | Exact git diff produced by QodeX in the GREEN run: a clean 10-line addition implementing `no-snmpv2c-community` strictly inside `auditor/audit.py`. |
| `01-green-status.txt` | `git status --short` after the GREEN run confirming zero edits outside `auditor/audit.py` (no files touched under `testdata/`). |
| `01-green-tests.log` | Post-GREEN `unittest` verification output: `Ran 6 tests in 0.002s — OK` (`exit 0`). |
| `01-green-cli.log` | Human-readable CLI output from running `auditor/audit.py` against all 3 synthetic configs: `core-sw-01.cfg: PASS`, `branch-rtr-02.cfg: FAIL (4 findings)`, `edge-rtr-01.cfg: FAIL (5 findings)`, `Total: 9 findings across 3 device(s)` (`exit 1` as expected for non-compliant configs). |
| `01-green-cli.json` | JSON output from `auditor/audit.py` detailing all 9 findings across the 3 synthetic devices, including the newly implemented `no-snmpv2c-community` findings. |
| `green.receipt.json` | Cryptographically signed QodeX run receipt (`sha256-chain+hmac-sha256`) for the GREEN run (`verdict: "GREEN"`, `scope: "auditor"`, `verify.ok: true`). |
| `02-rollback-qodex.ndjson` | Full NDJSON event stream of the fail-closed rollback run (`exit 1`, 4 iterations, `6,469` tokens, `$0` cost): QodeX removed `ssh-v2`, `--verify` failed, and QodeX automatically rolled back (`verdict: "ROLLED-BACK"`, `reverted: true`, `1 file(s) restored`). |
| `02-rollback-post.diff` | `git diff` after the rollback run (`0` bytes), proving `auditor/audit.py` and `testdata/` were restored byte-for-byte to their pre-rollback GREEN state. |
| `02-rollback-status.txt` | `git status --short` after the rollback run confirming clean repository state relative to the GREEN baseline. |
| `02-rollback-post-tests.log` | Post-rollback `unittest` run: `Ran 6 tests in 0.001s — OK` (`exit 0`), proving the working tree remained green after the rejected edit was reverted. |
| `rollback.receipt.json` | Signed QodeX run receipt for the rollback run (`verdict: "ROLLED-BACK"`, `files[0].reverted: true`, `verify.ok: false`). |
| `tampered.receipt.json` | Copy of `green.receipt.json` with a 1-byte tamper (`"scope": "auditor"` changed to `"buditor"`) used to prove offline tamper detection. |
| `03-verify-green.json` | Offline `qodex receipt verify --json` output on the unredacted GREEN receipt (`exit 0`: `overall: "PASS"`, `chain: "INTACT"`, `signature: "valid"`). |
| `03-verify-rollback.json` | Offline `qodex receipt verify --json` output on the unredacted rollback receipt (`exit 0`: `overall: "PASS"`, `chain: "INTACT"`, `signature: "valid"`). |
| `03-verify-tampered.json` | Offline `qodex receipt verify --json` output on the 1-byte-tampered receipt (`exit 1`: `overall: "FAIL"`, `chain: "INTACT"`, `signature: "invalid"`). |
