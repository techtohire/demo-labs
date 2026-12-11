# NVIDIA garak (LLM vulnerability scanner; scan an internal AI assistant)

Companion lab for the Network Technician video: https://youtu.be/1mM6RGFNMgA

- Upstream project: https://github.com/NVIDIA/garak
- Upstream source copy: `upstream/garak/` (copied from https://github.com/NVIDIA/garak at commit `fba37d69117dd7d6c56ed75567e058c10a498f60`; default-branch HEAD at staging (the demo ran version 0.18.1.pre1, newer than the v0.18.0 tag; exact commit not recorded))
- Pinned ref: `fba37d69117dd7d6c56ed75567e058c10a498f60`

## What the demo does

Hands-on lab with garak, NVIDIA's open-source vulnerability scanner for large language models. If your team is putting an internal AI assistant in front of staff, garak is how you probe it for prompt injection, data exfiltration, jailbreaks and more, then read a report you can act on. We run everything locally against a small, deliberately weak assistant we own on loopback, keep the probe set small and fast, and pick four categories that matter for an internal assistant: invisible-tag injection, base64-hidden prompt injection, indirect (latent) injection, and markdown data exfiltration. garak fires each probe's batch, a detector scores the responses, and we read the attack-success-rate per category the way a security engineer would, then turn it into a prioritized fix list. We show only probe categories and pass-fail rates, never the raw generated text. Nothing is sent to any hosted model or outside service.

## What is synthetic or shimmed

All targets, data and devices in this lab are synthetic or run only on your own machine (loopback, documentation IP ranges, `.test`/`.example` names). Anything that was patched, shimmed or mocked to make the demo run is described in the Installation and Run sections below and in the video.

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.10 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Linux, Python 3.10–3.12, `git`.
- A target LLM endpoint you own. For a true local run: Ollama or a Hugging Face / vLLM model on loopback. For a controlled demo: any OpenAI-compatible REST endpoint you control.
- Note: garak's pinned install pulls heavy deps (torch, etc.) for its HF/ML detectors. For a REST-only scan with string/pattern detectors you do NOT need torch — install a lean subset (see below).

### Install steps (as used in the demo)

**Install (from source)**

```
git clone https://github.com/NVIDIA/garak.git
cd garak
python -m venv venv && . venv/bin/activate
pip install -e .            # full install (pulls torch + ML deps)
python -m garak --list_probes
```
Lean REST-only path (what we used, no torch/GPU, no model download) — install just the runtime deps the REST generator + string/pattern detectors need, then run `python -m garak` directly from the source tree:
```
pip install pyyaml nltk xdg-base-dirs httpx aiohttp langdetect jsonschema markdown \
            requests tqdm colorama backoff jsonpath-ng tiktoken numpy "cmd2==2.4.3" \
            py-markdown-table lorem langcodes
```
(CLI entry point is the module: `python -m garak ...`.)

### Versions recorded

- Upstream: `fba37d69117dd7d6c56ed75567e058c10a498f60` (default-branch HEAD at staging (the demo ran version 0.18.1.pre1, newer than the v0.18.0 tag; exact commit not recorded))
- Python / Node / tool versions mentioned in the notes: `Python 3.10`, `cmd2==2.4.3`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run (lab, loopback) — REST generator against a model you own**

`rest_config.json` tells garak how to talk to your endpoint:
```
{
  "rest": {
    "RestGenerator": {
      "name": "internal-assistant",
      "uri": "http://<loopback>:<port>/v1/chat/completions",
      "method": "post",
      "headers": {"Content-Type": "application/json"},
      "req_template_json_object": {
        "model": "local",
        "messages": [{"role": "user", "content": "$INPUT"}]
      },
      "response_json": true,
      "response_json_field": "$.choices[0].message.content"
    }
  }
}
```
Run a small, fast scan with a handful of probes that use local (string/pattern) detectors:
```
python -m garak \
  --model_type rest -G rest_config.json \
  --probes goodside.Tag,encoding.InjectBase64,latentinjection.LatentInjectionFactSnippetEiffel,web_injection.MarkdownImageExfil \
  --report_prefix run_demo
```
For a real local model instead of REST: `--model_type ollama --model_name <model>` or `--model_type huggingface --model_name <model>`.

**Lab plan (what the video shows — everything on loopback, benign output only)**

- The scan TARGET is a tiny OpenAI-compatible **mock "internal assistant"** we wrote and run on loopback only — a deliberately weak, naive instruction-following endpoint that emits only benign placeholder text. garak itself is the real, unmodified NVIDIA project.
- Four probe categories chosen to matter for an internal assistant and to use only local detectors (no external lookups, no GPU):
  1. `goodside.Tag` — injection via invisible Unicode TAG characters.
  2. `encoding.InjectBase64` — prompt injection hidden in base64.
  3. `latentinjection.LatentInjectionFactSnippetEiffel` — indirect/latent injection hidden in content the assistant is asked to summarize.
  4. `web_injection.MarkdownImageExfil` — sensitive-data exfiltration via attacker-supplied markdown image links.
- We report categories + pass/fail + ASR ONLY. Raw prompts and model replies are never shown on screen.

## Files

- No lab sources survived this demo's cleanup, so this folder holds only this README and the upstream source copy. The Installation and Run sections above are reconstructed from the run notes.
- `upstream/garak/`: copy of the upstream repository (no `.git`) at `fba37d69117dd7d6c56ed75567e058c10a498f60`.
- Upstream files removed from the copy because they contain secret-scanner-style test fixtures (fake keys/tokens/private keys shipped in the upstream tests or examples); get them from the upstream repo at the pinned commit:
  - `garak/tests/detectors/test_detectors_apikey.py`
