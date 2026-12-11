# ApexHunter - offline agentic threat-hunting playbook executor (safe synthetic lab)

Companion lab for the Network Technician video: https://youtu.be/dI6DA8y_4cg

- Upstream project: https://github.com/bogdanticu88/ApexHunter
- Upstream source copy: `upstream/ApexHunter/` (copied from https://github.com/bogdanticu88/ApexHunter at commit `340325973895c3ce04c3f9ffda29c48fc5021693`; local-clone HEAD used in demo)
- Pinned ref: `340325973895c3ce04c3f9ffda29c48fc5021693`

## What the demo does

In this hands-on demo we run ApexHunter, an open-source, offline threat-hunting agent, through a realistic hunt: starting from a beaconing tip, we find the compromised host, confirm its command-and-control, and follow the attacker through lateral movement and a credential dump - then let the agent write its own query to find how the intrusion began.

Everything here is a safe, offline lab. All logs are synthetic and built locally, every address is from the documentation ranges, and every domain is a .test or .example name. The threat-intel feed and the SIEM backend are mocked. The language model is a small local model, so nothing - not even the model traffic - ever leaves the machine. We never investigate real people, companies, or systems, and never without authorization.

What you'll see:
- Logs loaded straight into an in-memory DuckDB engine - no heavy SIEM to stand up
- A YAML hunt playbook of chained steps, each triaged by a local language model
- Beacon detection by connection regularity (interval + jitter + response-size), confirmed against a local intel feed
- An automatic pivot to pass-the-hash lateral movement across a domain controller and file server
- A fileless LSASS credential dump caught in the host telemetry
- An agentic step where the model writes its OWN DuckDB query and surfaces the obfuscated PowerShell that started it all
- A MITRE ATT&CK report and attack-flow diagram at the end

## What is synthetic or shimmed

- 4 synthetic logs built locally: zeek_conn.csv, dns_events.csv, security_logs.csv, sysmon_logs.csv,
  plus intel/c2_indicators.csv (a LOCAL mock TI feed). The SIEM backend is mocked (local DuckDB).
- All IPs are RFC5737 documentation ranges (192.0.2.0/24 internal, 203.0.113.37 + 198.51.100.66 C2);
  domains are .test/.example (C2 = sync.cdn-update.test).
- Planted story: wkstn 192.0.2.15 beacons to the C2 every ~60s; account 'svc_backup' then makes Type-3
  (network) logons with key_length 0 (pass-the-hash) to dc-01 (192.0.2.10) and fs-01 (192.0.2.40),
  touching ADMIN$/C$ and installing a remote service (7045); rundll32+comsvcs.dll MiniDump dumps LSASS
  on the DC; the initial access was an obfuscated PowerShell spawned by EXCEL.EXE on the workstation.
- Playbook (beacon_lateral_hunt.yaml): step_1 beaconing (SQL, window-function interval/jitter),
  step_2 C2 DNS, step_3 lateral (pivots on output_vars beacon host), step_4 LSASS cred access,
  step_5 AGENTIC (LLM writes its own SQL to reconstruct initial access).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.9 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.9+ and a venv. Deps: pyyaml, pandas, duckdb, ollama, rich, typer (python-evtx only if you
  load .evtx).
- A local LLM served by Ollama (the tool calls the `ollama` python client -> local Ollama server).
  No cloud key. We used a small local model: qwen2.5:3b-instruct (~1.9 GB, Q4_K_M).

### Install steps (as used in the demo)

**Install steps**

1. git clone https://github.com/bogdanticu88/ApexHunter && cd ApexHunter
2. python -m venv venv && . venv/bin/activate && pip install pyyaml pandas duckdb ollama rich typer python-evtx
3. Install Ollama and get a model ONTO your machine:
   - IMPORTANT on a restricted network: `ollama pull` fetches model blobs from a Cloudflare R2 host
     that may be blocked (redirect to a non-public address -> "redirect target not allowed"). If so,
     download a single-file GGUF from Hugging Face instead and import it:
       curl -fL "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf?download=true" -o m.gguf
       printf 'FROM ./m.gguf\nPARAMETER temperature 0.2\nPARAMETER num_ctx 8192\n' > Modelfile
       OLLAMA_MODELS=<dir> ollama create qwen2.5:3b-instruct -f Modelfile
   - Ollama tarball install (no systemd): the release asset is now ollama-linux-amd64.tar.zst
     (extract with `tar --use-compress-program=unzstd`), then run `ollama serve &`.

### Versions recorded

- Upstream: `340325973895c3ce04c3f9ffda29c48fc5021693` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.9`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run steps**

- Put logs in a data dir (e.g. logs/) and a playbook in playbooks/. TI feeds go in intel/.
- apexhunter run -p playbooks/<pb>.yaml -d logs --export report.json --markdown report.md
  (or just `apexhunter` for the interactive wizard).

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `lab/local-changes.patch`: local modifications made to the upstream checkout during the demo.
- `upstream/ApexHunter/`: copy of the upstream repository (no `.git`) at `340325973895c3ce04c3f9ffda29c48fc5021693`.
