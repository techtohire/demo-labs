# CTIParsor - CTI report to validated STIX 2.1 (safe synthetic lab)

Companion lab for the Network Technician video: https://youtu.be/J7PUWYSr_V8

- Upstream project: https://github.com/Stixaly/CTIParsor
- Upstream source copy: `upstream/CTIParsor/` (copied from https://github.com/Stixaly/CTIParsor at commit `06de35965c775b6910560ad3979a61c099a9fb45`; local-clone HEAD used in demo)
- Pinned ref: `06de35965c775b6910560ad3979a61c099a9fb45`

## What the demo does

In this hands-on demo we run CTIParsor, an open-source threat-intelligence agent that turns an unstructured threat report into a validated STIX 2.1 bundle, with evidence behind every claim.

Everything here is a safe, synthetic lab. We use a made-up vendor advisory about a fictional threat group and a fictional backdoor, and every indicator is a documentation or example value. We never investigate real people, companies, or systems, and we never do so without authorization.

What you'll see:
- Deterministic extraction first: regular-expression indicators of compromise plus a MITRE ATT&CK name gazetteer, then a local embedding model that proposes candidate techniques
- A real data-governance guardrail that refuses to send an unmarked, restricted report to a remote model until the report is legitimately marked shareable
- LLM enrichment behind a strict evidence gate: every proposed relationship needs a verbatim supporting quote, or it is refuted or held and never reaches the bundle
- ATT&CK techniques normalized offline against a local knowledge base, with no lookup of the target over the network
- A validated STIX 2.1 bundle ready for any intelligence platform

## What is synthetic or shimmed

- Input: a MADE-UP vendor advisory (input/lab-advisory.md), header marked FICTIONAL / SYNTHETIC
  DATA ONLY and "describes no real organization, person, or system."
- Fictional actor GULLWING SPIDER (alias TEMP.Saltmarsh), fictional backdoor SPINDLERAT.
- Story: spearphishing .xlsm -> obfuscated PowerShell -> scheduled task "WidgetUpdater" ->
  LSASS credential dump -> HTTPS C2 beacon to two documentation IPs (203.0.113.47 primary,
  198.51.100.23 fallback) + example/.test domains; one fictional CVE (CVE-2026-55555).
- All IOCs from documentation ranges (RFC5737) and .example/.test domains - nothing routable/real.
- Run 1 (unmarked/AMBER): Stage 3 skipped by the egress gate (captured refusal).
- Run 2 (STIX_TLP=CLEAR, 2f disabled): full enrichment.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.11+ and a venv.
- An OpenAI-compatible chat endpoint for the LLM stage. We used the lmstudio provider pointed at
  an OpenAI-compatible endpoint with model gpt-4.1 (OPENAI_API_KEY in env). lmstudio is the clean
  path vs vllm (vllm sends chat_template_kwargs that the OpenAI API rejects).
- No torch is required by the light requirements. The semantic TTP stage needs
  sentence-transformers + a small spaCy model (en_core_web_sm) for richer extraction; it degrades
  gracefully if absent.
- All reference data (gazetteer.json, mitre_index.json, embeddings, STIX schemas) ships committed
  under pipeline/data/, so the core pipeline runs fully offline.

### Install steps (as used in the demo)

**Install steps**

1. git clone https://github.com/Stixaly/CTIParsor && cd CTIParsor
2. python -m venv venv && . venv/bin/activate
3. pip install -r requirements.txt
4. (optional, richer extraction) pip install sentence-transformers spacy && python -m spacy download en_core_web_sm
5. Configure the LLM provider via env (provider=lmstudio, LMSTUDIO_BASE_URL/LMSTUDIO_API_KEY/
   LMSTUDIO_MODEL, or OPENAI_API_KEY for an OpenAI-compatible endpoint).

### Versions recorded

- Upstream: `06de35965c775b6910560ad3979a61c099a9fb45` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run steps**

- Put one report file in input/ (a local file; the tool does not fetch the target over the network).
- AMBER / default run (shows the governance gate refusing cloud enrichment):
    python main.py input/<report>      # unmarked -> TLP:AMBER -> Stage 3 skipped
- CLEAR / shareable run (full enrichment):
    STIX_TLP=CLEAR python main.py input/<report> --disable-stage 2f
  (2f is CVE/NVD enrichment; disable it to avoid any external NVD lookup.)
- Output bundle is written under output/ (output/full.json in our run).

## Files

- No lab sources survived this demo's cleanup, so this folder holds only this README and the upstream source copy. The Installation and Run sections above are reconstructed from the run notes.
- `upstream/CTIParsor/`: copy of the upstream repository (no `.git`) at `06de35965c775b6910560ad3979a61c099a9fb45`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `CTIParsor/tests/test_settings_api.py`
