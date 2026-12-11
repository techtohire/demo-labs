# LuaN1aoAgent v2.0.0 Hands-On: Graph-Based Autonomous Security Assessment (Local Lab)

Hands-on authorized local lab exploring [LuaN1aoAgent v2.0.0](https://github.com/SanMuzZzZz/LuaN1aoAgent) (`luaniao-security-agent@2.0.0`, pinned upstream commit `78c1d38948c77788a89a8a49923bd200d0c6789c`) — a TypeScript + Pi SDK graph-based security agent featuring a **Planner / Executor / Observer (P-E-O)** architecture, SQLite + JSONL tri-graph persistence, and a compiled Go `traffic-proxy` sidecar, driven 100% by local Ollama (`qwen3:8b`, zero cloud API keys).

> **Upstream repository (linked only, not copied):** https://github.com/SanMuzZzZz/LuaN1aoAgent (`78c1d38948c77788a89a8a49923bd200d0c6789c`)
> **Authorization & Scope:** All tests target strictly our self-owned loopback server (`lab/lab_target.py` on `127.0.0.1:18545`) with explicit `--scope 127.0.0.1` and `--max-run-time-ms` caps.

## What This Lab Proves

1. **Scenario 1 — Fail-Closed Sandbox Guardrail (`EXECUTOR_SANDBOX_MODE=docker`, `3.46s`):**
   - Running LuaN1aoAgent v2 with its default `EXECUTOR_SANDBOX_MODE=docker` on a host without a Docker daemon immediately exits (`rc=1`) with:
     `Error: EXECUTOR_SANDBOX_MODE=docker requires a running Docker daemon; refusing to fall back to an unsandboxed mode`
   - Proves the runtime fails closed by design instead of silently dropping sandbox isolation.
2. **Scenario 2 — Live P-E-O Tri-Graph Execution in Linux `node:25-slim` + Compiled Go `traffic-proxy`:**
   - Windows note: LuaN1aoAgent's `traffic-proxy` enforces POSIX `0700` Unix socket permissions (`traffic-proxy socket directory must have mode 0700`), so running inside a Linux `node:25-slim` container (`--network host`) with a compiled `16.6 MB` pure-Go `traffic-proxy` binary resolves cleanly.
   - Observed live telemetry persisted in `/tmp/luaniao-rt`:
     - **All 4 roles active:** `planner`, `executor`, `observer`, `runtime`
     - **57 durable events** across **33 distinct event types** in `execution.jsonl`, plus **4 graph deltas** in `graph-deltas.jsonl`, `state.sqlite`, `traffic-proxy-ca.crt`, and **2** `executor-sessions/*.jsonl` logs
     - **Planner (`3,080` tokens)** decomposed our loopback goal into 3 concrete DAG tasks: `task:fetch_robots`, `task:fetch_status`, and `task:fetch_audit`
     - **Traffic proxy ready (`true`)** and **Executor** dispatched a real tool call under turn-budget tracking (`remainingTurns=9 -> 7`)
3. **Scenario 3 — Built-In Security & Artifact-Store Unit Tests (`17/17` Pass, `0` Fail):**
   - Running `node --test` on `dist/test/cli-options.test.js` and `dist/test/artifact-store.test.js` inside `node:25-slim` passed **17 of 17 tests** verifying credential redaction, symlink-escape rejection, workspace boundary enforcement, and strict CLI option validation.

## Quickstart

```bash
# 1. Build server (Node.js 25+) and compile the Go traffic-proxy binary
npm install && npm run build:server
docker run --rm -v "$PWD":/app -w /app/traffic-proxy golang:alpine \
  sh -c 'mkdir -p bin && go build -o bin/traffic-proxy .'

# 2. Run all 3 lab scenarios (fail-closed Docker check, live node:25-slim P-E-O run, 17/17 unit tests)
python lab/run_scenarios.py
```

## Lab Layout

- `lab/lab_target.py` — Self-owned loopback HTTP target (`127.0.0.1:18545`).
- `lab/run_scenarios.py` — Automated runner executing all 3 scenarios and saving `evidence/01-luaniao-scenarios.json`.
- `evidence/01-luaniao-scenarios.json` — Raw verified metrics from `execution.jsonl`, `graph-deltas.jsonl`, fail-closed check, and unit tests.
