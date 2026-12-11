# Goose CLI (v1.61.1) NetOps CIDR Auditor Builder Lab

Isolated offline lab running **Goose CLI** (`1.61.1` from `aaif-goose/goose`) headless (`goose run --no-session --with-builtin developer`) against local Ollama `qwen3:8b` (`http://127.0.0.1:11434`) to build a Python NetOps CLI tool (`cidr_audit.py`) from a written specification (`SPEC.md`).

## Upstream Project

- Repository: https://github.com/aaif-goose/goose
- Pinned upstream commit tested: `fa09753f35bfbfc42686c79b2f7e59268ceb9e56`
- Binary version tested: `goose 1.61.1` (`goose-x86_64-unknown-linux-gnu.tar.bz2`)

> Note: Per lab repository policy, upstream source code and binaries are not mirrored in this folder. Download Goose directly from the upstream GitHub releases page above.

## Setup & Reproduction

```bash
mkdir -p ~/remake-goose-bin
curl -fsSL https://github.com/aaif-goose/goose/releases/download/stable/goose-x86_64-unknown-linux-gnu.tar.bz2 -o ~/remake-goose-bin/goose.tar.bz2
tar -xjf ~/remake-goose-bin/goose.tar.bz2 -C ~/remake-goose-bin
~/remake-goose-bin/goose --version   # 1.61.1

# Run Scenario 1 (spec-to-CLI build) & Scenario 2 (independent verification):
python3 lab/run_scenarios.py
# Run Scenario 3 (self-repair feedback test):
python3 lab/run_repair.py
```

## Verified Evidence Summary

Raw output recorded in [`evidence/01-goose-scenarios.json`](evidence/01-goose-scenarios.json):

| Scenario | Elapsed | Exit Code | Observed Result |
| --- | --- | --- | --- |
| Scenario 1 — Headless Spec Build (`--max-turns 8`) | `94.01s` | `0` | Goose's `developer` extension created `/tmp/goose-netops-lab/cidr_audit.py` (50 lines) |
| Scenario 2a — Clean RFC 5737 Inventory | `0.06s` | `0` | `{"total_subnets": 3, "oversized": [], "overlaps": [], "status": "PASS"}` |
| Scenario 2b — Risky Inventory (Overlap + `/8`) | `0.29s` | `1` | Caught real bug: `TypeError: Object of type IPv4Network is not JSON serializable` on line 46 |
| Scenario 3 — Repair Feedback (`--max-turns 6`) | `42.43s` | `0` | Goose ran the failing command via shell tool, diagnosed `TypeError`, but printed the fix in Markdown without calling `text_editor` (`repair_verified: false`) |

### Key Engineering Takeaway

Goose `1.61.1` cleanly executes local Ollama tool calls (`developer` file creation and shell runs) with zero cloud keys, but on an 8B model (`qwen3:8b`) it exhibited two real behaviors you must guard against in CI: (1) omitting unit tests under tight `--max-turns`, and (2) "talk-instead-of-edit" during repair turns. Always gate agent output behind independent automated tests.
