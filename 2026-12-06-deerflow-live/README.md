# ByteDance DeerFlow v2.2.0 — Local NetOps Research Assistant Lab

## What Is ByteDance DeerFlow?

[ByteDance DeerFlow](https://github.com/bytedance/deer-flow) is an open-source deep-research and super-agent harness built on LangGraph and LangChain. It provides sandboxed file tools, sub-agents, extensible skills, an embedded Python client (`DeerFlowClient`), a terminal workbench (`deerflow` CLI/TUI), a FastAPI Gateway, and a persistent memory subsystem (`DeerMem`).

In this live lab, we install DeerFlow `v2.2.0` inside an Ubuntu 24.04 lab vee em, connect it exclusively to a local Ollama `qwen3:8b` model on `127.0.0.1:11434` (no cloud API keys), disable web search and host shell access, mount fictional AS 65100 BGP reference notes read-only at `/mnt/netops-notes`, generate a BGP security brief from those local files, persist an operational correction in DeerMem, and verify cross-session recall from a brand-new client and thread.

- **Upstream repository:** `https://github.com/bytedance/deer-flow`
- **All lab fixtures are fictional:** RFC 5737 documentation prefixes (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), RFC 6996 private ASNs (`AS 65100`–`AS 65200`), and `.example` hostnames.

---

## Pinned Versions

All versions below were recorded from the live Ubuntu 24.04 lab vee em (see `lab/versions.env` and `evidence/versions.txt`):

| Component | Pinned / Observed Version |
| --- | --- |
| ByteDance DeerFlow | `v2.2.0` (commit `58fc5bd5b8e6ea46538e9481ba06ca2a46e14e2a`) |
| `deerflow-harness` | `2.2.0` |
| `deerflow-extension-api` | `0.2.9` |
| `langchain-ollama` | `1.1.0` |
| `ollama` (Python client) | `0.6.1` |
| `langgraph` | `1.2.9` |
| `langchain` | `1.3.14` |
| `fastapi` | `0.136.1` |
| `textual` | `8.2.7` |
| `uv` | `0.13.13` |
| Python | `3.12.3` |
| Ollama server | `0.40.21` (loopback `127.0.0.1:11434` only) |
| Local LLM | `qwen3:8b` (`8.2B`, `Q4_K_M`, `5.2 GB`, digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`) |
| Node.js / `pnpm` | Not installed in base vee em (Next.js frontend skipped; CLI/TUI + FastAPI Gateway used) |

### Patches & Pins Disclosure

- **Upstream source patches (`lab/patches/`):** None required. DeerFlow `v2.2.0` ran unmodified from upstream tag `v2.2.0`.
- **Dependency installation:** Installed using upstream's own `uv.lock` via `uv sync --locked --extra ollama` so the native `langchain_ollama:ChatOllama` integration is included without modifying lockfiles.
- **No vendored upstream code:** Upstream DeerFlow is cloned fresh into the working directory inside the vee em; this repository contains only our lab scripts, fixtures, config template, verification checks, evidence, and documentation.

---

## Install & Configuration Summary

The full on-camera command sequence is in `lab/ONCAMERA.md`, and the automated runner is `lab/run_deerflow_demo.sh`. In summary:

1. Verify `python3`, `ollama`, and local `qwen3:8b` on `127.0.0.1:11434`.
2. Install `uv` (`0.13.13`) and shallow-clone DeerFlow `v2.2.0`:
   ```bash
   git clone --depth 1 --branch v2.2.0 https://github.com/bytedance/deer-flow.git ~/deerflow-lab/deer-flow
   ```
3. Sync backend dependencies with the official Ollama extra:
   ```bash
   cd ~/deerflow-lab/deer-flow/backend
   uv sync --locked --extra ollama
   ```
4. Stage `lab/fixtures/*.md` and render `lab/config.yaml.tmpl` to `config.yaml`:
   - Model: `langchain_ollama:ChatOllama`, `model: qwen3:8b`, `base_url: http://127.0.0.1:11434`, `reasoning: false`, `supports_thinking: false`, `num_ctx: 12288`, `keep_alive: "30m"`, `temperature: 0.2`.
   - Tools: Only local sandbox file tools (`ls`, `read_file`, `glob`, `grep`, `write_file`). `web_search`, `web_fetch`, and `bash` are removed (`allow_host_bash: false`).
   - Sandbox mount: Local AS 65100 fixtures mounted read-only at `/mnt/netops-notes`.
   - Memory: `deermem` enabled (`storage_class: file`, `retrieval_adapter: fts5`, `guaranteed_categories: [correction]`).

---

## How to Run

### Option 1: Step-by-Step On-Camera Runbook

Follow `lab/ONCAMERA.md` inside the Ubuntu 24.04 lab vee em in a fresh `~/deerflow-lab` directory.

### Option 2: Automated End-to-End Script

Run the full 6-stage install, demo, and Gateway check from a fresh target directory inside the vee em:

```bash
bash lab/run_deerflow_demo.sh ~/deerflow-lab
```

### Verification Suite

Run `tests/run_checks.sh` inside the vee em against the lab directory to validate pinned versions, loopback-only bindings, local-only config, generated brief, persisted memory, fresh-session recall, Gateway endpoints, timings, and hygiene:

```bash
bash tests/run_checks.sh ~/swarm-deer
```

Observed verification result (`evidence/06_run_checks_output.txt`): **34 passed, 0 failed** (exit code `0`).

---

## What We Observed (Real Timings & Results)

All timings were measured on CPU-only `qwen3:8b` (`reasoning: false`, `num_ctx: 12288`) inside the Ubuntu 24.04 lab vee em (`evidence/timings.json`):

| Step | Thread / Scope | Elapsed | Tool Calls | Tokens (In / Out) | Observed Result |
| --- | --- | --- | --- | --- | --- |
| Cold smoke test (`ls` on `/mnt/netops-notes`) | Smoke test | `388.78s` | 1 (`ls`) | ~6,050 prompt eval | Listed local fixture directory (~356s cold prompt eval + 32.8s cached follow-up). |
| `step1_bgp_brief` | `as65100-brief` | `602.18s` | 4 parallel `read_file` at `109.6s` | `15,018` / `704` (`15,722` total) | Generated 1,617-char BGP security brief (`evidence/01_bgp_security_brief.md`) citing all 4 local notes with inline `[citation:...]` markers. |
| `step2_correction` | `as65100-brief` | `271.86s` | `0` | `9,441` / `59` (`9,500` total) | Acknowledged cutover to strict `drop-Invalid` mode and RTR TCP port `8282` (`evidence/02_correction_reply.txt`). |
| `step3_memory_persist` (passive DeerMem) | Background flush | `205.00s` | — | — | Extracted 2 facts (`passed_confidence=2`), but both were rejected by v2.2.0's strict `scope == "user"` gate. |
| `step3_memory_persist` (explicit API) | `MemoryManager.create_fact` | `0.05s` | — | — | Persisted `correction` fact `fact_ee036337` (`revision: 1`, `memory.json`, markdown fact file, FTS5 index). |
| `step4_memory_recall` | `as65100-recall-fresh` (new client & thread) | `48.86s` | `0` | `6,225` / `75` (`6,300` total) | Accurately recalled strict `drop-Invalid` mode on `edge-r1`/`edge-r2` and RTR TCP port `8282` (`evidence/04_memory_recall.txt`) with no stale values (`monitor-only`/`3323`). |

### CLI, TUI & FastAPI Gateway Observations

- **Embedded client & CLI/TUI:** `DeerFlowClient` and `uv run deerflow --help` (`textual==8.2.7` TUI and headless `--print`/`--json`/`--cli` modes) work natively (`evidence/05_cli_help.txt`).
- **FastAPI Gateway (`127.0.0.1:8001`):**
  - `GET /health` → `200 OK` (`{"status":"healthy","service":"deer-flow-gateway"}`)
  - `GET /docs` → `200 OK` (`DeerFlow API Gateway - Swagger UI`)
  - `GET /api/models` and `GET /api/memory` → `401 Unauthorized` under DeerFlow `v2.2.0`'s fail-closed default authentication policy (`evidence/05_gateway_checks.json`).
- **Next.js Web Frontend:** Requires Node.js and `pnpm`, which are not pre-installed in the base lab vee em, so this demo uses the embedded Python client, CLI/TUI, and FastAPI Swagger UI on loopback.

---

## Honest Limits on an 8B CPU-Only Model

1. **Context window requirement (`num_ctx: 12288`):** Even with skills disabled (`available_skills=set()`), DeerFlow's harness system prompt plus file tool schemas is ~6,050 tokens. Ollama's default `num_ctx=4096` silently truncates the harness prompt; raising `num_ctx` to `12288` is mandatory.
2. **CPU-only inference latency:** Cold prompt evaluation on CPU runs around `~19–24 tok/s` and token generation around `~1.6 tok/s`, so the first multi-tool research turn takes ~10 minutes (`602.18s`). Keeping `keep_alive: "30m"` preserves the KV cache so the fresh-session recall turn finishes in `48.86s`.
3. **Passive DeerMem extraction scope-gate on 8B:** During `step3_memory_persist`, passive DeerMem extraction with `qwen3:8b` ran for `205.0s` and extracted 2 candidate facts that passed the confidence threshold, but `qwen3:8b` did not satisfy DeerFlow `v2.2.0`'s strict `scope == "user"` filter (`scope: 2` rejected). To demonstrate reliable cross-session memory on an 8B local model, `lab/run_demo_client.py` records this passive-extraction observation transparently and then calls DeerFlow's official `MemoryManager.create_fact(..., category="correction", user_id="default")` API, which injects the correction into `step4_memory_recall`.

---

## Repository Layout

- `lab/fixtures/` — Fictional AS 65100 reference notes (`INDEX.md`, `as65100-profile.md`, `rpki-rov.md`, `bgpsec.md`, `rfc9234-otc.md`).
- `lab/versions.env` — Pinned DeerFlow, Python, Ollama, and package versions.
- `lab/config.yaml.tmpl` — Local-only DeerFlow configuration template.
- `lab/run_demo_client.py` — End-to-end `DeerFlowClient` runner with per-step timing and token logging.
- `lab/run_deerflow_demo.sh` — One-command 6-stage demo script.
- `lab/ONCAMERA.md` — Exact ordered commands for the live on-camera recording in `~/deerflow-lab`.
- `prompts/PROMPTS.md` — Exact chronological prompts sent to DeerFlow / `qwen3:8b`.
- `tests/run_checks.sh` — 34-assertion verification suite.
- `evidence/` — Sanitized raw outputs, timings, memory snapshots, Gateway checks, and verification log.
- `narration.txt` — Spoken narration script derived strictly from observed results.

## On-camera run (2026-12-07, recorded live in a fresh lab VM restored from a clean checkpoint)

The video records a clean install in `~/deerflow-lab` following `lab/ONCAMERA.md`. Raw outputs from that run are in `evidence/oncamera/`.

| Step | Real time | Result |
| --- | --- | --- |
| Whole runner (`time`) | 55m31s | All four steps completed |
| Step 1 BGP brief | 2291 s | First tool call at 418 s (cold model load + ~6k-token harness prompt). 4 parallel `read_file` calls, then `write_file` + built-in `present_files`. 35,161 input / 2,520 output tokens. |
| Step 2 correction | 446 s | Correct two-sentence acknowledgement, no tools |
| Step 3 passive DeerMem flush | 300 s | Timed out: `flushed=false`, 0 facts. Runner used the explicit `create_fact` fallback (category `correction`, source `manual`). |
| Step 4 fresh-session recall | 285 s | Correct: strict drop-Invalid, RTR on TCP 8282 |
| Gateway | - | `/health` 200, `/docs` 200, `/api/models` and `/api/memory` 401 (fail-closed auth) |

What we observed in the brief (`evidence/oncamera/01_bgp_security_brief.md`):
- Facts are accurate and cited to the four local notes; most text is copied nearly verbatim from the notes.
- 594 words, although the prompt asked for under 350.
- One slip: it says the edge routers are "configured with RTR service on TCP port 3323"; in the notes the validators serve RTR on 3323 and the routers are clients.
- The RFC 9234 section restates the generic rules but does not map roles to AS 65100's five peering sessions, which the prompt asked for.
- Passive memory extraction did not work on CPU `qwen3:8b` in this run (in the rehearsal run it extracted 2 facts that the v2.2.0 user-scope gate rejected). Cross-session memory injection of the explicitly stored correction did work.
