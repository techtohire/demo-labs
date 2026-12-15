# ARTEX vs DVWA: AI pentest agent with 3 confirmed findings (2026-12-14)

Lab folder for the Network Technician video showing **ARTEX**, an open-source autonomous pentest console, confirming three findings against **DVWA** (Damn Vulnerable Web Application) in a **local, self-owned, authorized lab**.

- Upstream project: https://github.com/RuoJi6/ARTEX
- DVWA image used: `vulnerables/web-dvwa` (Docker Hub)
- YouTube video (full live demo): https://youtu.be/vvvy88tV2dg
- Short findings walkthrough: https://youtu.be/jEdeaN8I5c8
- Website: https://www.techtohire.com · Help with related topics: https://www.techtohire.com/about

> This folder contains only our own notes, an example task spec and helper scripts. It does **not** include a copy of the upstream ARTEX code. Clone or install ARTEX from the upstream repo.

## What the video shows

ARTEX task **"DVWA demo"** and its Findings tab with three confirmed results:

| # | Finding | Severity | DVWA page |
|---|---------|----------|-----------|
| 1 | SQL Injection | High | `/vulnerabilities/sqli/` |
| 2 | Reflected XSS | Medium | `/vulnerabilities/xss_r/` |
| 3 | OS Command Injection | High | `/vulnerabilities/exec/` |

The agents used a local OpenAI-compatible LLM endpoint serving a Qwen3 14B model with a 16K context window.

## Lab layout

- One Ubuntu 24.04 vee em (KVM guest) running Docker
- ARTEX (Docker Compose from the upstream repo), web UI on `http://localhost:8787`
- DVWA container bound to the Docker bridge only: `http://172.17.0.1:8081`
- LLM: any OpenAI-compatible endpoint (for example Ollama) serving a Qwen3 14B model at 16K context

Nothing in this lab is exposed to the internet, and every target is owned by us.

## Steps

1. Start DVWA bound to the Docker bridge only: `scripts/dvwa-up.sh`
2. Open DVWA once, create/reset the database, and set **DVWA Security = Low**.
   In our private lab copy we also made the vulnerable pages reachable without the login form, because the agents struggled with the login CSRF token. Only do this on an isolated lab target.
3. Install ARTEX from https://github.com/RuoJi6/ARTEX and sign in to its web UI.
4. In ARTEX settings, add an LLM model profile pointing to your OpenAI-compatible endpoint (Qwen3 14B, 16K context) and mark it active.
5. Create a task using `examples/task-spec.example.json` (adjust the URL to your own lab target).
6. Watch the Sessions / Findings tabs. Open each finding to review the summary, overview, impact and related traffic.

See `lab-notes.md` for tips and `narration.txt` for the video narration.

## Safety

Only test systems you own or have written permission to test. Keep scope limited to the lab target URL.
