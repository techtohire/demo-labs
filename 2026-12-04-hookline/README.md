# Hookline - AI phishing & email-triage agent (safe synthetic lab)

Companion lab for the Network Technician video: https://youtu.be/g7fiKmSMnS8

- Upstream project: https://github.com/umairhaider-dev/hookline
- Upstream source copy: `upstream/hookline/` (copied from https://github.com/umairhaider-dev/hookline at commit `c1ae8b384507fd10335bf643b619c5717804e40a`; default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Pinned ref: `c1ae8b384507fd10335bf643b619c5717804e40a`

## What the demo does

Hookline is an open-source phishing and email-triage agent for SOC analysts. It pairs deterministic email checks (SPF/DKIM/DMARC, sender and reply-to alignment, lookalike and homoglyph domains, link-text mismatch, credential forms, risky attachments and social-engineering language) with a language-model second opinion, then combines them with transparent scoring into one verdict: malicious, suspicious or likely safe. The model can only raise the score, never lower it; links are never fetched and attachments are never opened.

In this hands-on, everything runs in a local lab on three synthetic email samples built by hand: a clean internal IT notice, a credential-phishing message using a homoglyph lookalike domain, and a business email compromise (BEC) wire-fraud request. The model is routed to a local endpoint and external threat-intelligence lookups are disabled, so the tool makes no network calls of its own; personal data is redacted before anything reaches the model. Every email domain uses reserved example/test names and every IP uses a documentation range. We only analyze email we own or are authorized to test.

## What is synthetic or shimmed

Fictional company "Northwind Traders" on reserved northwind-traders.example. Three hand-built .eml files:
1. 01-clean.eml  - internal IT maintenance notice; SPF/DKIM/DMARC pass; only link = company intranet.
2. 02-credential-phish.eml - from no-reply@n0rthwind-traders.test (homoglyph, zero-for-o of .example),
   SPF/DKIM/DMARC fail, reply-to on mail-support-team.test, HTML credential form, anchor text shows the
   real portal but href points to the fake domain. RFC5737 Received IP 203.0.113.45.
3. 03-bec-wire-fraud.eml - CEO display-name spoof: display embeds j.whitfield@northwind-traders.example,
   actual sender office.exec1842@consultant-mail.test; reply-to on secure-reply-desk.test; urgent/secret
   EUR wire request; SPF/DKIM/DMARC all PASS (teaching point). RFC5737 Received IP 198.51.100.77.
Build with Python email.message (BEC From via email.headerregistry.Address so parseaddr keeps the spoof).

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.11 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.11+. `pip install -e ".[anthropic]"` (editable clone) for the Anthropic cloud provider,
  or default Ollama provider (local, needs an Ollama server on :11434 with a model such as llama3.1:8b).
- No Docker. No Kubernetes. External threat-intel (VirusTotal/AbuseIPDB/URLhaus) is OFF unless API keys
  are set -> with no keys Hookline makes NO network requests of its own.

### Install steps (as used in the demo)

**LLM routing used in this demo (OpenAI gpt-4.1, no Anthropic/Ollama key)**

Hookline's AnthropicProvider uses the anthropic SDK's BETA Messages API (beta.messages.create with
output_config structured outputs + server-side fallbacks). It has no base_url arg but the SDK honors
ANTHROPIC_BASE_URL. We stood up a LiteLLM proxy that exposes the Anthropic Messages API and routes to
openai/gpt-4.1, then set ANTHROPIC_BASE_URL + ANTHROPIC_API_KEY so the UNMODIFIED tool talks to gpt-4.1:
  pip install "litellm[proxy]"
  litellm-config.yaml:
    model_list: [{model_name: claude-proxy, litellm_params: {model: openai/gpt-4.1, api_key: os.environ/OPENAI_API_KEY}}]
    general_settings: {master_key: sk-lab-1234}
  litellm --config litellm-config.yaml --port 4000
  export ANTHROPIC_BASE_URL=http://127.0.0.1:4000  ANTHROPIC_API_KEY=sk-lab-1234
LiteLLM DID translate the beta output_config structured-output calls to gpt-4.1 and back (verified).

**hookline.toml used**

[llm] provider="anthropic"  anthropic_model="claude-proxy"  anthropic_effort="low"  redaction="auto"
  [checks] protected_domains=["northwind-traders.example", "microsoft.com", "paypal.com", ...]
  [threat_intel] enabled=false     # no external lookups
(API keys come only from env, never the TOML; secrets in the TOML are rejected.)

### Versions recorded

- Upstream: `c1ae8b384507fd10335bf643b619c5717804e40a` (default-branch HEAD at time of staging (no release tags; exact commit unknown))
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run steps**

hookline -c hookline.toml analyze lab/01-clean.eml            --format terminal|json
  hookline -c hookline.toml analyze lab/02-credential-phish.eml --format terminal|json
  hookline -c hookline.toml analyze lab/03-bec-wire-fraud.eml   --format terminal|json

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/hookline/`: copy of the upstream repository (no `.git`) at `c1ae8b384507fd10335bf643b619c5717804e40a`.
