# PCAP Hunter (AI-assisted threat-hunting workbench)

Companion lab for the Network Technician video: https://youtu.be/hSZFw8FJTiw

- Upstream project: https://github.com/ninedter/pcap-hunter
- Upstream source copy: `upstream/pcap-hunter/` (copied from https://github.com/ninedter/pcap-hunter at commit `cf839a43f6747e3f8d8ad021889d74e0cdbd10a6`; tag v3.1.0 (latest release; exact version unknown))
- Pinned ref: `cf839a43f6747e3f8d8ad021889d74e0cdbd10a6`

## What the demo does

Hands-on lab with PCAP Hunter, an open-source AI-assisted threat-hunting workbench for SOC and DFIR analysts. We generate a synthetic lab capture ourselves, run the Integrations API on loopback with OSINT disabled, and watch the pipeline flag a sixty-second beacon on a non-standard port. The result includes high-severity MITRE ATT&CK hypotheses and an IOC feed ready for SIEM or SOAR. Only a self-generated lab PCAP is used — no third-party or public systems are contacted.

If you need help with this topic, visit www.techtohire.com/about and submit a request.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Linux, Python 3.11–3.13, `git`, `tshark` (`sudo apt-get install tshark`).
- Optional: Zeek (fuller DNS/TLS stages), YARA, WeasyPrint (PDF). Without Zeek the pipeline still runs and emits a `zeek_failed` warning.

### Install steps (as used in the demo)

**Install (venv, no Docker)**

```
git clone https://github.com/ninedter/pcap-hunter.git
cd pcap-hunter
python3 -m venv venv && . venv/bin/activate
pip install -r requirements-runtime.txt
# or: python3 scripts/install.py --yes
```

### Versions recorded

- Upstream: `cf839a43f6747e3f8d8ad021889d74e0cdbd10a6` (tag v3.1.0 (latest release; exact version unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (what we actually ran)**

```
export PCAP_HUNTER_API_KEY="$(openssl rand -hex 32)"
export PCAP_HUNTER_FEED_KEY="$(openssl rand -hex 32)"
PYTHONPATH=. uvicorn app.api.app:create_app --factory --host 127.0.0.1 --port 8000

# Submit a lab-only PCAP (OSINT off — no third-party lookups)
curl -X POST http://127.0.0.1:8000/api/v1/pcaps \
  -H "Authorization: Bearer $PCAP_HUNTER_API_KEY" \
  -F "pcap=@lab-beacon.pcap" -F "name=lab-branch-beacon" -F "osint_enabled=false"

# Poll job → GET /api/v1/jobs/{id}/result ; IOC feed → /api/v1/iocs.json
```
UI alternative: `streamlit run app/main.py` (or `make docker-up` where Docker exists).

**Isolated lab plan (LAB CAPTURES ONLY)**

- Generate your own PCAP with Scapy (documentation/TEST-NET addresses only) or use the project's `tests/fixtures/tiny.pcap`. Never capture or analyze third-party/production traffic without authorization.
- Our lab PCAP: RFC1918 client talking to TEST-NET hosts, plus a 60-second TCP/4444 beacon to `203.0.113.77` and long-label DNS queries. No packets leave your machine.
- OSINT disabled (`osint_enabled=false`) so VirusTotal/AbuseIPDB/etc. are not contacted.
- State on screen that only self-generated / public sample captures were used.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/pcap-hunter/`: copy of the upstream repository (no `.git`) at `cf839a43f6747e3f8d8ad021889d74e0cdbd10a6`.
