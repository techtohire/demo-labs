# LuaN1aoAgent (SanMuzZzZz) — graph-based autonomous security agent

Companion lab for the Network Technician video: https://youtu.be/kSpKA6gEnQM

- Upstream project: https://github.com/SanMuzZzZz/LuaN1aoAgent
- Upstream source copy: `upstream/LuaN1aoAgent/` (copied from https://github.com/SanMuzZzZz/LuaN1aoAgent at commit `78c1d38948c77788a89a8a49923bd200d0c6789c`; local-clone HEAD used in demo)
- Pinned ref: `78c1d38948c77788a89a8a49923bd200d0c6789c`

## What the demo does

LuaN1aoAgent is an open-source, graph-based autonomous security-assessment agent. Instead of hiding its reasoning inside the model, it thinks in an explicit graph and splits the work across three roles: a Planner that turns a goal into a task graph with dependencies, an Executor that runs tools for one bounded task in an isolated workspace, and an Observer that turns the run into a durable, traceable knowledge graph.

This is a lab-only, defensive demo. The agent runs entirely against a self-hosted, deliberately weak practice web app on a loopback address, inside a sandbox with its own network, so it never touches any external, third-party, or production system. The focus is on what is new here versus a generic pentest tool: graph-based planning and replanning.

Watch the Planner build a task graph (an enumeration task, then one task per endpoint, each with its dependency and success criteria), the Executor run tools in its workspace, and the Observer build a knowledge graph of hosts, services, endpoints, evidence, and confirmed weaknesses, promoting a hypothesis to a vulnerability only when evidence supports it and replanning as the graph grows. On the practice app the run confirms an exposed configuration-backup path, a command-injection point, and a default administrator login, flags version disclosure and missing security headers, and honestly records what was NOT vulnerable. Exploit payloads are intentionally omitted, and every finding comes with concrete remediation.

Only run tools like this against systems you own or are explicitly authorized to test.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Linux/macOS, `git`, Node. package.json says Node **25+** (for built-in `node:sqlite`); it ran on **Node 24.22** here because `node:sqlite` is already available — `npm ci` only warns on engines (it does not hard-fail without `engine-strict`). Install Node 25 if you hit a hard engine check.
- Build tools `make` + `g++` (better-sqlite3 native build, installed for the QodeX demo).
- **Go** (for the traffic-proxy Gateway): `npm run build:traffic-proxy` builds `traffic-proxy/bin/traffic-proxy`. Without it the run crashes with `spawn .../traffic-proxy ENOENT`. Go 1.27 on your machine built it in seconds.
- An OpenAI-compatible LLM (Chat Completions). Config via `.env`: `LLM_API_KEY`, `LLM_API_BASE_URL`, `LLM_DEFAULT_MODEL`, `LLM_API_TYPE=openai-completions`.
- Docker is only RECOMMENDED (preferred transparent Gateway). Without Docker it uses Linux **Bubblewrap** or a `workspace` executor fallback — set `EXECUTOR_SANDBOX_MODE=workspace` (or `bubblewrap`). No Docker was used here.

### Install steps (as used in the demo)

**Install / build (from source — what we used)**

```
git clone https://github.com/SanMuzZzZz/LuaN1aoAgent.git
cd LuaN1aoAgent
npm ci
npm run build                 # tsc + web build
npm run build:traffic-proxy   # REQUIRED Go gateway binary (even in workspace mode)
# .env: LLM_API_KEY / LLM_API_BASE_URL / LLM_DEFAULT_MODEL=gpt-4.1 / LLM_API_TYPE=openai-completions
```
Run: `node dist/src/cli.js --goal "<text, with an explicit IPv4 target>" --scope 127.0.0.1 --max-cycles 8 --max-parallel-tasks 2 --max-run-time-ms 600000 --jsonl --no-tui`
- `--jsonl --no-tui` gives a linear durable event stream (best for recording/curation). The default TTY TUI is a full-screen timeline (harder to replay through the frame pipeline).
- `--scope` is the network authorization root; the Planner refuses to widen it. Loopback-only goal keeps it on the practice target.

**Safe lab (REUSED the PentestAgent loopback setup — /opt/pentestlab)**

- Target: the same deliberately weak **Acme branch-router portal** (`/opt/pentestlab/lab/target.py`) bound to `127.0.0.1:8080`. All data fake. Planted: exposed `/backup/br-rtr-01-running-config.bak`, SQL-injectable `/search`, simulated command-injection `/tools/ping`, `admin:admin` on `/admin/`, version/banner disclosure.
- Isolation: `lua-sandbox.sh` (adapted from `/opt/pentestlab/lab/sandbox.sh`) starts an LLM bridge OUTSIDE, then enters **bubblewrap `--unshare-all`** (own net namespace = loopback only) binding `/opt/pentestlab` and the repo. External egress fails closed (verified: `curl https://... -> 000`). `EXECUTOR_SANDBOX_MODE=workspace` avoids nesting bwrap.
- LLM bridge: `./llm_bridge_strip.py` (needs aiohttp — a venv). Holds the real `OPENAI_API_KEY` outside the sandbox, allowlists only OpenAI paths, and (see compat note) strips unsupported fields. Inside, `fwd.py` maps `127.0.0.9:4000` to the bridge's unix socket. The key never enters the sandbox.

**IMPORTANT compat note (lab bridge normalizes the request — agent unmodified)**

The Pi SDK sends a `thinking` field on chat-completions even at thinking level "off". Real cloud **gpt-4.1 rejects it with HTTP 400** ("Unrecognized request argument supplied: thinking"), which stalls the Planner (12 deferred failures). Rather than patch the agent/SDK, the **lab LLM bridge strips `thinking` (and `reasoning_effort`) from the request body** before forwarding to api.openai.com (logged as `stripped=thinking`). LuaN1aoAgent itself is unmodified. Not needed with a model/endpoint that accepts `thinking`. Worth an upstream issue.

### Versions recorded

- Upstream: `78c1d38948c77788a89a8a49923bd200d0c6789c` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Node 24.22`, `Node 25`, `Go 1.27`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

See the scripts in `lab/` (start the mock target first, then the agent script) and the captured logs in `lab/logs/`.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/LuaN1aoAgent/`: copy of the upstream repository (no `.git`) at `78c1d38948c77788a89a8a49923bd200d0c6789c`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `LuaN1aoAgent/test/web-server-get-api.test.ts`
