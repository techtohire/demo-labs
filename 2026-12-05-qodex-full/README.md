# QodeX CLI (v2.40.0) Local-First Scoped & Verified Coding Agent Lab

Isolated lab running **QodeX CLI** (`@qodex/cli 2.40.0` from `QodeXcli/QodeX`) inside `node:22-bookworm --network host` against local Ollama `llama3.1:8b` (`http://127.0.0.1:11434`) to test QodeX's native CI/CD governance primitives: `--scope`, `--verify`, `--rollback-on-fail`, and HMAC-signed tamper-evident `--receipt` verification (`qodex receipt verify`).

## Upstream Project

- Repository: https://github.com/QodeXcli/QodeX
- Pinned upstream commit tested: `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`
- Package version tested: `@qodex/cli 2.40.0`

> Note: Per lab repository policy, upstream source code and `node_modules` are not mirrored in this folder. Clone and build QodeX directly from the upstream repository above.

## Setup & Reproduction

```bash
# Build QodeX 2.40.0 cleanly inside node:22-bookworm (includes native better-sqlite3):
git clone --depth 1 https://github.com/QodeXcli/QodeX ~/remake-qodex
docker run --rm --network host -v ~/remake-qodex:/qodex node:22-bookworm \
  bash -lc 'cd /qodex && npm install --no-audit --no-fund && npm run build && node ./bin/qodex.mjs --version'

# Run the scoped + verified + signed-receipt NetOps auditor lab:
docker run --rm --network host \
  -e QODEX_BIN=/qodex/bin/qodex.mjs -e QODEX_WORK_DIR=/tmp/qodex-ws -e PY_BIN=python3 \
  -v ~/remake-qodex:/qodex -v "$PWD":/lab \
  node:22-bookworm python3 /lab/lab/run_scenarios.py
```

## Verified Evidence Summary

Raw output recorded in [`evidence/01-qodex-scenarios.json`](evidence/01-qodex-scenarios.json):

| Check | Observed Value |
| --- | --- |
| QodeX Version / Upstream SHA | `2.40.0` / `498d4cd` |
| Local LLM / Cost | Ollama `llama3.1:8b` (`21,164` tokens, `$0.0000`, `76.01s`) |
| Governance Flags | `--scope src/`, `--verify 'python3 -m unittest tests/test_auditor.py'`, `--receipt receipt.json` |
| Observed Run Verdict | `ROLLED-BACK (writes reverted — clean tree)` when `llama3.1:8b` printed pseudo-tool JSON instead of executing `edit_text` and `--verify` exited `1` |
| Cryptographic Receipt (`qodex receipt verify`) | `PASS` (`rc=0`, `1.14s`) — `chain INTACT`, `signature valid · keyId 4d8b2817a4ce`, `schema valid`, `actions 2` |
| Baseline Smoke Run (`--verify` omitted) | `GREEN (changes kept)` (`14,598` tokens, `$0.0000`, `2` iterations, `44s`) |

### Key Engineering Takeaway

Unlike generic coding agents that silently exit `0` when an 8B local model prints a pseudo-tool call as plain text, QodeX `2.40.0`'s built-in `--verify` + `--rollback-on-fail` + signed `--receipt` pipeline failed closed (`exit 1`), kept the working tree clean (`ROLLED-BACK`), and emitted an HMAC-signed audit receipt verified by `qodex receipt verify`.
