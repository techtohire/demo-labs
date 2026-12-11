# Goose — an open-source coding agent builds a network-engineer CLI tool (netcheck) from a spec: real plan, edits, a red→green test fix, and working output on synthetic data

Companion lab for the Network Technician video: https://youtu.be/PNFZzcgWL2Y

- Upstream project: https://github.com/aaif-goose/goose
- Upstream source: NOT copied (repository is larger than ~300 MB). Clone it at the pinned commit: `git clone https://github.com/aaif-goose/goose && cd goose && git checkout 66a0e6ce7c1cbe7da735779adcbf2035144f2906` (tag v1.61.1)
- Pinned ref: `66a0e6ce7c1cbe7da735779adcbf2035144f2906`

## What the demo does

Can an open-source coding agent build a genuinely useful tool for network engineers - not a toy, but something you'd actually run? In this video I hand Goose a one-page spec and let it build "netcheck": a Python CLI that parses saved "show ip bgp summary" and "show interfaces" output from several routers, flags down BGP neighbors and interface error-counter spikes, writes its own pytest tests, runs them, debugs its own failures until they go green, and emits a CSV + markdown report.

The best part is the part most demos skip: Goose runs its tests, they fail on the real Cisco output format, and the agent reasons about why, rewrites its parser, and fixes its own code until every test passes. Real plan, real edits, a real red-to-green, and the finished tool's real output - all captured from an actual session driven by GPT-4o.

Goose is an open-source, on-machine AI agent (built in Rust) that's now an Agentic AI Foundation project at the Linux Foundation. Its developer extension gives it real file-editing and shell tools, so it can plan, build, test, and debug a project autonomously.

Important: everything here runs in an isolated sandbox. The device outputs are synthetic and use the reserved documentation IP ranges - no real network is touched.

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

- No Docker. OPENAI_API_KEY (box injects it). Model gpt-4o. netcheck itself is pure Python 3 stdlib + pytest.
- Install Goose CLI (headless, no interactive config):
  `curl -fsSL https://github.com/aaif-goose/goose/releases/download/stable/download_cli.sh | CONFIGURE=false bash`
  → binary at ~/.local/bin/goose (v1.61.1 at capture time).
- Config ~/.config/goose/config.yaml:
    GOOSE_PROVIDER: openai
    GOOSE_MODEL: gpt-4o
    extensions: { developer: { type: builtin, name: developer, enabled: true } }

### Install steps (as used in the demo)

**Expected output (real captured run — out/goose_build.log)**

- PLAN: argparse CLI; group files by device; BGP parser (non-numeric State/PfxRcd = down); interface parser
  (input/CRC/output errors vs threshold); print summary + write report.csv + report.md; exit non-zero.
- WRITES: netcheck.py, then test_netcheck.py (tests load the real ./data files and assert the exact findings).
- RED→GREEN (the payoff): first `pytest -q` → 3 failed, 1 passed. Goose reasons the interface format needs BLOCK
  parsing, rewrites the parser; next run → ValueError int('9876 CRC,') from the trailing comma; fixes the split; keeps
  re-running (…2 failed…1 failed…) until `4 passed in 0.01s` GREEN. Genuine multi-step self-debug, no human edits.
- RUN: `python netcheck.py --data data` flags core-rtr-1 (198.51.100.6 Idle + Gi0/1 spike), core-rtr-2 (Gi0/2 spike),
  core-rtr-3 (203.0.113.41 Active); leaves the admin-down Gi0/1 alone; exits 1. report.csv = 4 rows; report.md grouped
  by device. All reproduced after a clean `git checkout`/pytest.

### Versions recorded

- Upstream: `66a0e6ce7c1cbe7da735779adcbf2035144f2906` (tag v1.61.1)
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab + tool)**

1. Lab (all synthetic, RFC5737; built by me). An empty git repo `project/` with ONLY spec.txt + data/:
   - data/ holds 6 files, saved show-command output for 3 routers (core-rtr-1/2/3), each with a `_bgp.txt`
     (show ip bgp summary) + `_interfaces.txt` (show interfaces). Planted problems:
       * core-rtr-1: neighbor 198.51.100.6 Idle (DOWN); neighbor 198.51.100.2 up/142 prefixes (OK);
         Gi0/1 input errors 15234 + CRC 9876 (SPIKE); Gi0/0 clean.
       * core-rtr-2: all neighbors up; Gi0/2 output errors 7321 (SPIKE).
       * core-rtr-3: neighbor 203.0.113.41 Active (DOWN); Gi0/1 administratively down, all-zero counters (must NOT flag).
   - spec.txt: the BUILD SPEC for netcheck (argparse --data/--threshold/--csv/--md; non-numeric State/PfxRcd = down;
     input/CRC/output errors > threshold (default 1000) = spike; stdout summary + report.csv (device,type,item,detail,
     severity) + report.md; exit non-zero on problems; pytest tests). CRITICAL: the spec ends with an EXPECTED FINDINGS
     section that anchors the tests to the REAL ./data files + the exact expected findings, AND notes the IOS format
     quirk (the counter NAME follows the number, e.g. "15234 input errors", and an interface spans several lines → parse
     per interface BLOCK, not line-by-line). Without that anchor, a one-shot build passes self-invented tests but is
     broken on the real Cisco format.
2. `goose run -i spec.txt` (tee the whole session to out/goose_build.log). Goose plans, writes netcheck.py +
   test_netcheck.py, runs pytest, debugs the failures, re-runs until green, then runs the tool and writes the reports.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- Upstream copy omitted: the repository exceeds ~300 MB. Clone it yourself: `git clone https://github.com/aaif-goose/goose && cd goose && git checkout 66a0e6ce7c1cbe7da735779adcbf2035144f2906`.
