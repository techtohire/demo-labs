# Trivy MCP Server — AI-driven CVE triage of local dependencies (local lab)

Companion lab for the Network Technician video: https://youtu.be/IVUA422MEyk

- Upstream project: https://github.com/aquasecurity/trivy-mcp
- Upstream source copy: `upstream/trivy-mcp/` (copied from https://github.com/aquasecurity/trivy-mcp at commit `076c9b4ed23b460a598ba6b3fe644ad73e737113`; tag v0.0.20 (latest release; exact version unknown))
- Pinned ref: `076c9b4ed23b460a598ba6b3fe644ad73e737113`

## What the demo does

An AI agent triages real CVEs with Trivy's official MCP server. Trivy, the widely used open-source vulnerability scanner from Aqua Security, is driven by a GPT-4.1 agent over the Model Context Protocol. The agent scans a small, network-facing service whose dependency lock files are years out of date, prioritizes the findings by severity and by whether a fix is available, explains which vulnerabilities actually matter for a service exposed to the network, bumps the pinned versions, and rescans to confirm the fixes.

Starting from 55 known vulnerabilities (4 critical, 25 high, 26 medium), the agent remediates the urgent findings, catches a package that needed a larger version jump on the first rescan, and drives the result down to zero critical and zero high, leaving only medium-severity follow-ups. Everything is captured from a real run.

Disclosures shown on screen: this is a lab. Only local dependency lock files on disk are scanned, with no containers and no Docker. Trivy's vulnerability database is a public database that it downloads over the network, and that download was cleaned up afterward. All targets and data are synthetic.

## What is synthetic or shimmed

- A tiny network-facing REST service "edge-api" bound to loopback (127.0.0.1), not actually run.
- `requirements.txt` pins 7 deliberately stale Python deps: Flask 0.12.2, Werkzeug 0.14.1, Jinja2 2.10,
  requests 2.19.1, urllib3 1.24.1, PyYAML 3.13, cryptography 2.3.
- `package-lock.json` pins lodash 4.17.4 and minimist 1.2.0.
- Trivy scans the lock files directly by pinned version string — no pip/npm install needed; editing
  the file and rescanning reflects the new versions. Give the agent sandboxed read_file / apply_edit /
  create_file tools so it can bump versions in the WORK dir only (disclose the file-edit capability on screen).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- A Trivy binary (this lab used Trivy 0.77.0, downloaded from the GitHub release tarball).
- Python 3.12 venv with `mcp` and `openai` for the agent harness.
- An OpenAI API key in the environment (your machine injects OPENAI_API_KEY; `from openai import OpenAI; OpenAI()` + model "gpt-4.1" works directly).
- Network note: Trivy downloads its vulnerability database from a PUBLIC database over the network
  on first scan (~1.8 GB cache in this run). Disclose this. An offline DB (`trivy --download-db-only`
  on a connected host, then `--skip-db-update` with a copied cache) is the air-gapped alternative.

### Install steps (as used in the demo)

**Install**

1. Get Trivy: download the Linux-64bit tarball from the aquasecurity/trivy GitHub releases and extract `trivy`.
2. Install the MCP plugin: `trivy plugin install mcp`
3. Create the agent venv: `uv venv --python 3.12 agent_env` then `uv pip install --python agent_env/bin/python mcp openai`
4. Point Trivy's cache/data at a lab dir so it is easy to clean:
   `export XDG_DATA_HOME=.../xdg-data XDG_CACHE_HOME=.../xdg-cache TRIVY_CACHE_DIR=.../trivy-cache`

### Versions recorded

- Upstream: `076c9b4ed23b460a598ba6b3fe644ad73e737113` (tag v0.0.20 (latest release; exact version unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

- Start the MCP server (stdio transport): `trivy mcp -t stdio --trivy-binary /abs/path/to/trivy`
- The agent connects over stdio, lists tools, and calls:
  `trivy_version` → `scan_filesystem(target=<abs dir>, targetType="filesystem", scanType=["vuln"],
   outputFormat="json", severities=["CRITICAL","HIGH","MEDIUM"])` → `findings_list(batchID, minSeverity=...)`.
- CLI equivalent (no MCP): `trivy fs --scanners vuln --severity CRITICAL,HIGH,MEDIUM --format json <dir>`.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/trivy-mcp/`: copy of the upstream repository (no `.git`) at `076c9b4ed23b460a598ba6b3fe644ad73e737113`.
