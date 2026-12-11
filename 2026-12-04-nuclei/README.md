# Nuclei — a gpt-4.1 agent drives ProjectDiscovery's nuclei to map a synthetic loopback attack surface, triage/prioritize, and write an exposure report (info-disclosure / leaked-secrets / exposed-panels / outdated-software)

Companion lab for the Network Technician video: https://youtu.be/X1ha0T1sVsc

- Upstream project: https://github.com/projectdiscovery/nuclei
- Upstream source copy: `upstream/nuclei/` (copied from https://github.com/projectdiscovery/nuclei at commit `a8c88feb4a1c8e961b7902534ce3af97e9d524a4`; tag v3.11.1)
- Pinned ref: `a8c88feb4a1c8e961b7902534ce3af97e9d524a4`

## What the demo does

Can an AI agent run a real attack-surface recon the way a security engineer would? In this video, a GPT-4.1 agent drives Nuclei - the open-source vulnerability scanner from ProjectDiscovery - as a scoped tool to map a small web attack surface, triage what it finds, prioritize by real-world risk, and write an exposure report with remediation.

The agent fingerprints the services and flags outdated, end-of-life server software, then runs Nuclei's exposure and panel templates to uncover a leaked .env file full of credentials, an exposed .git/config that leaks a token, a public Swagger API definition, and an exposed phpMyAdmin panel running a badly outdated version. Then it does the part a raw scanner can't: it de-duplicates overlapping findings (two templates matching the same leaked file become one issue), separates real exposures from informational fingerprinting, ranks everything by risk, and writes a prioritized report with a findings table and concrete, per-finding remediation.

These are web exposure classes the earlier agent demos in this series haven't covered - information disclosure, leaked secrets, exposed management panels, and out-of-date software - rather than code injection or cloud posture.

Nuclei is a fast, template-driven scanner: thousands of community-written YAML templates, each with a request and matchers that confirm a specific finding, grouped into technologies, exposures, exposed panels, and more.

Important: everything here runs in an isolated lab. All target services run only on the loopback interface under made-up documentation names, with documentation-range data and entirely fake secrets. The agent's scanner tool is hard-scoped to the lab, so it only ever touches the authorized targets. No real domain, host, person, or public system is scanned. Every Nuclei finding shown is real captured output; only the targets are synthetic.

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

- No Docker. Go 1.27 to build nuclei (`GOBIN=~/go/bin go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest`
  -> ~/go/bin/nuclei, v3.11.1). OPENAI_API_KEY (box injects it); model gpt-4.1; `pip install openai` in a venv.
- Templates: `nuclei -update-templates` hit the GitHub API rate limit (403) -> instead `git clone --depth 1
  https://github.com/projectdiscovery/nuclei-templates ~/nuclei-templates` (git clone is not API-rate-limited). ~105MB.

### Install steps (as used in the demo)

Install the upstream project following its README: https://github.com/projectdiscovery/nuclei

### Versions recorded

- Upstream: `a8c88feb4a1c8e961b7902534ce3af97e9d524a4` (tag v3.11.1)
- Python / Node / tool versions mentioned in the notes: `Go 1.27`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab + agent)**

1. Lab (all loopback, synthetic, .test/.example, RFC5737, FAKE secrets): lab/mocksurface.py = one Python process,
   three ThreadingTCPServers on 127.0.0.1:8081/8082/8083, each a mock web service whose responses are hand-crafted to
   GENUINELY match a real nuclei community template:
     - shop.example.test:8081  -> GET /.env returns a Laravel-style .env (APP_KEY/APP_URL/DB_* ... text/plain, status
       200) -> fires laravel-env (HIGH) AND codeigniter-env (HIGH). Server banner nginx/1.14.0 (EOL) -> nginx-version +
       nginx-eol.
     - api.example.test:8082   -> GET /swagger.json|/api-docs returns '{"swagger":"2.0",...}' -> swagger-api (info);
       GET /.git/config returns '[core]...url = https://ci-bot:NOT_A_REAL_TOKEN_lab@git.example.test/...' -> git-config
       (MEDIUM, extractor pulls the token). Server banner Apache/2.4.29.
     - admin.corp.example:8083 -> GET / and /phpmyadmin/ return a phpMyAdmin login page (name="pma_username, alt=
       "phpMyAdmin, /pmahomme/, version 4.8.4) -> phpmyadmin-panel (info, extracts 4.8.4). Server banner Apache/2.4.29.
   Add the three names to /etc/hosts -> 127.0.0.1 (sudo). Start the mock, RECORD THE PID to out/mock.pid, stop by that
   pid (pkill gotcha: mocksurface.py is a bare-script cmdline). NOTE: set version_string() to emit the service banner so
   there's no duplicate default Python Server header.
2. lab/agent.py: a gpt-4.1 agent (openai SDK, chat.completions, temperature 0.2) with ONE tool, run_nuclei(groups,
   severity). groups map to template dirs: tech=http/technologies/, exposures=http/exposures/configs|apis,
   panels=http/exposed-panels/. The tool runs REAL nuclei scoped to the 3 lab URLs (-eid novnc-login-panel, -jsonl)
   and HARD-FILTERS results to lab ports {8081,8082,8083} before returning. System prompt: map -> find -> triage
   (dedupe same-file hits, separate informational) -> prioritize by risk -> write a markdown exposure report. Capture
   the whole session to out/recon_run.log; final report to out/exposure_report.md.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/nuclei/`: copy of the upstream repository (no `.git`) at `a8c88feb4a1c8e961b7902534ce3af97e9d524a4`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `nuclei/internal/tests/integration/generic_test.go`
  - `nuclei/internal/tests/integration/testdata/generic/auth/certificate/assets/client.key`
  - `nuclei/internal/tests/testutils/integration.go`
  - `nuclei/pkg/js/generated/ts/ssh.ts`
  - `nuclei/pkg/js/libs/ssh/ssh.go`
