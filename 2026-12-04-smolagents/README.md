# smolagents — a Hugging Face CodeAgent does network forensics on a synthetic packet capture: it WRITES AND RUNS its own Python with tshark/scapy to find a DNS tunnel, a port scan, and cleartext credentials, then writes an incident summary

Companion lab for the Network Technician video: https://youtu.be/iRhGGvQL0Zc

- Upstream project: https://github.com/huggingface/smolagents
- Upstream source copy: `upstream/smolagents/` (copied from https://github.com/huggingface/smolagents at commit `12c1bc820eca50ace6f80a21d90426d41d74f845`; tag v1.26.0)
- Pinned ref: `12c1bc820eca50ace6f80a21d90426d41d74f845`

## What the demo does

We hand a packet capture to an AI agent built with Hugging Face smolagents and watch it do network forensics. The agent does not just call canned tools - it writes its own Python at each step, runs it against the capture with tshark and scapy, finds each attack, proves it with packet evidence, and writes an incident report.

The signature idea in smolagents is the CodeAgent: instead of emitting tool calls as rigid JSON, it writes real Python and executes it in a sandboxed interpreter, calling the tools you give it plus a whitelist of libraries. For triage that is a natural fit, because investigating a capture is really a sequence of small analysis scripts. Here the agent gets one tool - a read-only tshark wrapper - plus permission to import scapy, and is driven by an OpenAI gpt-4.1 model.

The whole thing runs on a lab artifact. The 242-packet capture is generated with scapy so we control exactly what is in it: a majority of normal background traffic plus four problems woven through it. Every address is a documentation-only range, every domain ends in .example, and every credential is fake. Nothing here is real traffic or a real system, and everything shown is the agent's real captured output - the only synthetic part is the capture itself.

What you'll see:
- A synthetic capture with normal DNS, web, and TLS traffic plus four seeded problems
- The CodeAgent writing and running its own Python to orient itself, then spot a DNS-tunneling exfil channel - one host beaconing long encoded subdomains to an external nameserver
- It detecting a port scan - one source sweeping 47 ports on an internal server - and checking which answered open
- It recovering cleartext credentials from an FTP login and base64-decoding an HTTP basic-auth header
- It writing a full incident summary with findings, evidence, and recommended next steps, in seven steps start to finish

## What is synthetic or shimmed

All SYNTHETIC. RFC5737/TEST-NET IPs, .example domains, FAKE creds. Hosts: VICTIM 192.0.2.10, resolver
192.0.2.2, 192.0.2.11/12, server 192.0.2.20, C2 DNS 203.0.113.53, FTP 203.0.113.21, WEB 203.0.113.80,
scanner 198.51.100.66. Contents:
 (A) DNS tunneling — 15 TXT queries VICTIM->C2DNS under zone t.exfil.example, long base32 labels, index 000-014.
 (B) Port scan — SCANNER->SRV SYN to 47 ports; SYN-ACK on 22/80, RST on the rest.
 (C1) FTP cleartext — USER svc-backup / PASS L@b-ftp-Passw0rd! (RETR /backups/payroll-2026.csv).
 (C2) HTTP basic-auth — base64("admin:Labp@ss-w0rd-123") to /admin on intranet.corp.example.
 (D) Normal background — DNS/HTTP/HTTPS to .example domains.
 NOTE: a `Stream` class tracks TCP seq/ack per flow so tshark dissects BOTH FTP USER and PASS (static
 seq/ack made later packets look like retransmissions — fixed).

Synthetic capture only; no real traffic/systems/people. RFC5737 IPs, .example domains, FAKE credentials, stated
on screen as a lab artifact. The agent has a READ-ONLY tshark tool + scapy in a sandboxed interpreter — it reads
the evidence, changes nothing. Everything shown is the agent's real captured output; the only synthetic part is

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: version not recorded
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

mp4/srt/description/chapters live on .. Final project ~14M.
- Lab at ~/smolagents-lab: venv with smolagents[openai] 1.26.0 + scapy 2.8.0. tshark 4.4.19 at
  /usr/bin/tshark (editcap present; tcpdump absent). OPENAI_API_KEY from box.
- Model: OpenAIServerModel(model_id="gpt-4.1"). CodeAgent(max_steps=12, additional_authorized_imports=
  ["scapy","scapy.all","scapy.*","collections","re","base64","math","statistics","json"]).

### Install steps (as used in the demo)

Install the upstream project following its README: https://github.com/huggingface/smolagents

### Versions recorded

- Upstream: `12c1bc820eca50ace6f80a21d90426d41d74f845` (tag v1.26.0)
- Python / Node / tool versions mentioned in the notes: version not recorded
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**The agent run (lab/agent.py -> out/agent_run.log, 7 steps, REAL captured output)**

Tool: tshark(args) runs `tshark -r <PCAP> <args>`, returns stdout capped 8000 chars. The CodeAgent writes +
runs Python each step:
 - Step 1: protocol hierarchy (io,phs) + dump all DNS queries -> spots 15 encoded queries to t.exfil.example.
 - Step 2: parses/counts -> 15 queries, src 192.0.2.10, external NS 203.0.113.53, zone t.exfil.example = DNS tunneling.
 - Step 3: tcp.flags==0x02 -> SYNs; sees 198.51.100.66 fan out across ports on 192.0.2.20.
 - Step 4: counts 47 ports scanned; checks SYN-ACK -> open ports [22, 80].
 - Step 5: ftp.request.command USER/PASS + http.authorization -> reads FTP creds + Basic token.
 - Step 6: base64-decodes -> admin:Labp@ss-w0rd-123; summarizes background traffic.
 - Step 7: writes the INCIDENT SUMMARY (4 findings w/ evidence, attacker/victim, next steps).
All four findings correctly identified with packet evidence; both credential pairs decoded.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/smolagents/`: copy of the upstream repository (no `.git`) at `12c1bc820eca50ace6f80a21d90426d41d74f845`.
