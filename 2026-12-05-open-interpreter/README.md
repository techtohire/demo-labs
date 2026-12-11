# Open Interpreter — a local-execution agent troubleshoots a broken Linux network lab (DNS, a web app, a reverse proxy, TLS) with curl/ss/dig/openssl, editing config files, from 4 failing checks to 0 — unprivileged, auto_run scoped to a sandbox

Companion lab for the Network Technician video: https://youtu.be/GGJIbENNBYs

- Upstream project: https://github.com/OpenInterpreter/open-interpreter
- Upstream source copy: `upstream/open-interpreter/` (copied from https://github.com/OpenInterpreter/open-interpreter at commit `13061d2ce0ac35344f04c5285e795415cccf259d`; tag v0.4.2 (the demo used pip release 0.4.3, which has no git tag; v0.4.2 is the closest tag))
- Pinned ref: `13061d2ce0ac35344f04c5285e795415cccf259d`

## What the demo does

We hand a deliberately broken Linux networking lab to Open Interpreter - a local-execution AI agent that writes and runs its own shell and Python - and watch it troubleshoot the whole stack. It has four failing end-to-end health checks. It diagnoses each one with the real tools a network engineer reaches for (curl, ss, dig, openssl) plus the service logs, states the root cause, fixes the lab config file, and verifies the fix with a real request, until every check passes.

The lab is three small services on loopback: a backend web app, a TLS reverse proxy in front of it, and a tiny DNS resolver for the lab zone. We plant four faults: the DNS A record points the service name at the wrong address; the web app listens on the wrong port; the reverse proxy's upstream points at a dead port; and the proxy's TLS certificate is expired and carries the wrong subject name.

Everything is a sandbox. Every service runs on loopback on a high port, every hostname ends in .test, every address is a documentation range, and the certificate is a throwaway. The agent runs UNPRIVILEGED (never sudo) with auto-run scoped to the sandbox directory only, so it makes no root changes to the host and cannot touch anything outside the lab. We disclose that on screen. Everything shown is the agent's real captured output.

What you'll see:
- A check script reporting 4 of 4 failing
- The agent query the lab resolver with dig, find the wrong DNS record, correct it, and reload DNS
- A refused connection traced to the web app's wrong listen port in its config, fixed and restarted
- A 502 from the proxy traced to a dead upstream port, repointed at the live app
- An expired, wrong-SAN certificate inspected with openssl, regenerated with the correct SAN and valid dates
- The check script finishing at 0 of 4 failing, DNS, app, proxy, and TLS all healthy end to end

## What is synthetic or shimmed

Three small Python services, managed by ./svc.sh {start|stop|restart|reload} {dns|app|proxy|all}, logs in sandbox/logs/, PIDs in sandbox/run/:
- lab_dns.py — stdlib DNS on 127.0.0.1:5353, A records from sandbox/dns_records.json, SIGHUP reload.
- lab_app.py — backend web app, listen port from sandbox/app.conf, /healthz -> "ok".
- lab_proxy.py — TLS reverse proxy https://127.0.0.1:8443, re-reads sandbox/proxy.conf per request (upstream), cert loaded at start (cert change needs restart).
4 planted faults (./checks.sh -> 4/4 FAIL):
 1) DNS: web.lab.test -> 198.51.100.77 (should be 127.0.0.1).
 2) APP: app.conf port=9188, contract requires 9101 (curl 9101 refused).
 3) PROXY: proxy.conf upstream_port=9199 (dead; should be 9101) -> 502.
 4) TLS: sandbox/certs/server.crt expired (Apr 2024) + SAN=other.lab.test (wrong).
checks.sh exit code = number failing; verifies DNS via dig, app via curl :9101, proxy e2e via curl :8443, TLS via openssl (checkend + SAN). Fix path pre-verified to reach 0/4, then reverted to broken before the real run.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- open-interpreter's pinned tiktoken fails to build on your machine's only Python (3.13 > PyO3 0.20.3 max 3.12). Fix WITHOUT root: `uv python install 3.12` into /home (UV_PYTHON_INSTALL_DIR=./.uvpython), `uv venv --python 3.12`, `uv pip install open-interpreter` + `setuptools<81` (needed for pkg_resources). Venv at ./venv.
- `dig` was missing and apt-install is not allowed. Fetched unprivileged: `apt-get download bind9-dnsutils bind9-libs libjson-c5 liburcu8t64 libfstrm0 libprotobuf-c1 liblmdb0 libmaxminddb0 libjemalloc2 libuv1t64` then `dpkg -x` into ./opt; wrapper ./bin/dig sets LD_LIBRARY_PATH. (ss/curl/openssl/python3 were already present; nginx/dnsmasq NOT used - we run small Python services instead, fully unprivileged.)
- OPENAI_API_KEY from box env.

### Install steps (as used in the demo)

Install the upstream project following its README: https://github.com/OpenInterpreter/open-interpreter

### Versions recorded

- Upstream: `13061d2ce0ac35344f04c5285e795415cccf259d` (tag v0.4.2 (the demo used pip release 0.4.3, which has no git tag; v0.4.2 is the closest tag))
- Python / Node / tool versions mentioned in the notes: `python 3.12`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**The agent run (lab/agent.py -> out/agent_run.log + out/messages.json, REAL captured)**

auto_run=True scoped to the sandbox dir (CWD ~/oi-lab), unprivileged, PATH includes ./bin for dig. The agent, per layer:
 - DNS: `./bin/dig -p 5353 @127.0.0.1 web.lab.test` -> 198.51.100.77 (wrong); edits dns_records.json (jq) -> 127.0.0.1; `./svc.sh reload dns`; re-dig OK. 3/4.
 - APP: `curl -v http://127.0.0.1:9101/healthz` refused; app.log shows :9188; app.conf wrong; jq port=9101; restart app; curl -> 200 ok. 2/4.
 - PROXY: `curl -vk https://127.0.0.1:8443/healthz` -> 502; proxy.conf+log show dead upstream 9199; jq upstream_port=9101; restart proxy; curl -> 200. 1/4.
 - TLS: `openssl s_client | openssl x509` shows expired + SAN other.lab.test; `openssl req -x509 ... -subj /CN=web.lab.test -addext subjectAltName=DNS:web.lab.test`; restart proxy; openssl verify; `./checks.sh` -> 0/4.
Final: a numbered root-cause+fix summary. Independently re-ran checks.sh afterwards: 0/4 confirmed.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/open-interpreter/`: copy of the upstream repository (no `.git`) at `13061d2ce0ac35344f04c5285e795415cccf259d`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `open-interpreter/examples/Open_Interpreter_Demo.ipynb`
