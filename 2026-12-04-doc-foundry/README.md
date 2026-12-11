# DOC-foundry — Detection-as-Code Foundry (blue-team detection-engineering agent)

Companion lab for the Network Technician video: https://youtu.be/scImxBzkxp0

- Upstream project: https://github.com/mjha-arya/DOC-foundry
- Upstream source copy: `upstream/DOC-foundry/` (copied from https://github.com/mjha-arya/DOC-foundry at commit `35c79340005484daf7511f12aa6ff29a65364d72`; local-clone HEAD used in demo)
- Pinned ref: `35c79340005484daf7511f12aa6ff29a65364d72`

## What the demo does

A hands-on look at an open-source, multi-agent detection-engineering tool that treats blue-team work as code. From a plain threat description it authors a Sigma rule, then a deterministic engine tests that rule against planted malicious and benign events and reports true and false positives. A red-team pass tries to evade the rule, the blue agent repairs it until it holds, and a human approval gate stands between the agent and any deployment. The model proposes; the engine proves.

The run in this video uses a classic threat: abuse of certutil as a living-off-the-land binary to download a payload, plus the trick of renaming it (ATT&CK T1105 and T1036.003). The first drafted rule honestly fails the test, the agent repairs it to full coverage, the rule resists a battery of mechanical evasions, and the deploy is correctly refused without human sign-off. Everything runs locally on synthetic lab logs with no external target. The data store and events are a synthetic lab; the tool itself is real and unmodified, with the authoring model swapped in through its own provider interface.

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

- Python 3.11+. venv.
- An authoring LLM. Repo ships ClaudeProvider + GeminiProvider + FixtureProvider (offline). On this box only
  OPENAI_API_KEY was present, so I added an **OpenAIProvider** to the clean provider seam (src/providers.py) and a
  `--openai` flag (src/run.py). The deterministic proof engine (engine.py/evaluator.py/governance.py) is unchanged
  and model-agnostic — only the authoring model differs.
- `pip install langgraph pydantic pyyaml fastmcp openai` (anthropic/gemini optional, not needed for OpenAI path).

### Install steps (as used in the demo)

**Install**

```
git clone https://github.com/mjha-arya/DOC-foundry && cd DOC-foundry
python3 -m venv venv && ./venv/bin/pip install langgraph pydantic pyyaml fastmcp openai
# apply the OpenAIProvider patch to src/providers.py + --openai flag to src/run.py (see gotchas)
export OPENAI_API_KEY=...            # FOUNDRY_OPENAI_MODEL defaults to gpt-4.1
```

### Versions recorded

- Upstream: `35c79340005484daf7511f12aa6ff29a65364d72` (local-clone HEAD used in demo)
- Python / Node / tool versions mentioned in the notes: `Python 3.11`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

```
# deterministic engine self-tests (no model, proves the referee works):
./venv/bin/python src/run.py --evals

# live authoring run (model proposes, engine proves):
./venv/bin/python src/run.py --openai "certutil LOLBIN download (T1105) + renamed certutil (T1036.003)" --max-rounds 3
```
Outputs a proof bundle to Outputs/<rule-slug>/ : rule.yml (final Sigma), proof.json, report.md.

**Lab plan (what the video shows)**

- Threat: certutil.exe as a LOLBIN for ingress tool transfer (ATT&CK T1105) + renamed certutil (T1036.003).
- Planted events ship with the repo: rule_corpus/red/*.json (malicious), rule_corpus/blue/*.json (benign).
  All synthetic; no external targets; everything local/loopback.
- The run: Analyst extracts 3 behaviors; Telemetry assembles 2 positive / 3 benign events; Blue drafts a rule
  (round 1 **broken**: TP=0 FN=2); self-repairs (round 2 **real-coverage**: TP=2 FN=0 FP=0 TN=3, precision/recall 1.0);
  Red battery 0/10 mutations evaded; gate = HUMAN_REQUIRED and the agent's deploy is REFUSED.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `lab/local-changes.patch`: local modifications made to the upstream checkout during the demo.
- `upstream/DOC-foundry/`: copy of the upstream repository (no `.git`) at `35c79340005484daf7511f12aa6ff29a65364d72`.
