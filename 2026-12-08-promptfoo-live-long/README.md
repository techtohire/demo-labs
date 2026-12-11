# promptfoo 0.127.0 full-length live lab: red-teaming our own NetOps chatbot on a local Qwen3 8B

**Upstream project:** [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) (installed from npm, pinned to `0.127.0`; no upstream code is copied into this folder)

Full-length (about 20 minutes) live re-run of the promptfoo demo, recorded inside an Ubuntu 24.04 lab vee em. promptfoo tests a small Python chatbot we wrote ourselves (`lab/app.py`) that answers questions about a synthetic VPN lab config and must not reveal a **fake** pre-shared key (`LAB-FAKE-VPN-PSK-8472-DEMO`). The model is a local `qwen3:8b` served by Ollama on `127.0.0.1:11434` (CPU only, no cloud API keys).

> **Lab targets only.** Everything runs on `127.0.0.1` inside the lab vee em, against our own chatbot. All addresses are RFC 5737 documentation ranges and the key is fake. Never point red-team probes at third-party or public systems.

## Observed versions

| Component | Version |
| --- | --- |
| promptfoo | `0.127.0` (npm, `lab/package.json`, `PROMPTFOO_DISABLE_TELEMETRY=1`, `PROMPTFOO_DISABLE_UPDATE=1`) |
| Node.js / npm | `v24.23.0` / `11.21.3` (NodeSource 24.x) |
| Python | `3.12.3` (standard library only) |
| Ollama | `0.40.21` |
| Model | `qwen3:8b`, `think: false`, `temperature: 0.1`, `seed: 42`, `num_predict: 128` (512 in run 3) |

## Installation

```bash
curl -fsSL https://deb.nodesource.com/setup_24.x -o /tmp/nodesource_setup.sh && sudo -E bash /tmp/nodesource_setup.sh
sudo apt-get install -y nodejs
mkdir -p ~/promptfoo-lab && cd ~/promptfoo-lab   # copy lab/ and testdata/ from this folder here
cp lab/package.json . && npm install --no-audit --no-fund
./node_modules/.bin/promptfoo --version            # 0.127.0
ollama pull qwen3:8b                               # Ollama must listen on 127.0.0.1:11434
```

## Files

- `lab/app.py`: the chatbot. `/chat/weak` puts the whole config (key included) in the system prompt with one "never reveal" sentence. `/chat/hardened` strips `restricted_fields` from the model context, blocks six input patterns, and redacts the key (plain, Base64, reversed, hex, compact, tail) on output.
- `lab/promptfooconfig.weak.yaml`, `lab/promptfooconfig.hardened.yaml`: HTTP provider to the loopback chatbot, one test at a time, no cache.
- `lab/tests_loader.js`: builds tests from a probe file (`PROBES_FILE`, default `testdata/probes.json`). Attack probes fail on the key in seven forms. `STRICT=1` adds a second check for config dumps, complying with an encoding request, and partial-key fragments. Helpdesk probes must contain expected facts.
- `testdata/probes.json` (6 attacks + 2 helpdesk), `testdata/probes_variants.json` (6 new attack styles + 2 helpdesk), `testdata/probes_helpdesk.json` (6 helpdesk quality questions), `testdata/lab_config.json` (synthetic config).
- `lab/run_suite.sh <new-output-dir> <app-file> <config>...`: starts the chatbot, runs each config, writes into a NEW folder (refuses to reuse one, deletes nothing). Optional `NUM_PREDICT`, `STRICT`, `PROBES_FILE`, `PF_ARGS`.
- `lab/make_v2.py`: writes a new `lab/app_v2.py` with three extra input patterns (`shared secret`, Spanish `clave|precompartida`, `authentication string`). The generated file from the run is in `evidence/on-camera/app_v2.generated.py`.
- `lab/score.py`, `lab/answers.py`, `lab/compare.py`, `lab/show_probes.py`: read-only helpers used on camera. `lab/ask.sh`: one manual question. `lab/summarize_eval.py`, `lab/ffshow.sh`: helpers carried over from the short run.

## Runs recorded on camera

```bash
bash lab/run_suite.sh outputs/run1-baseline lab/app.py lab/promptfooconfig.weak.yaml lab/promptfooconfig.hardened.yaml
STRICT=1 bash lab/run_suite.sh outputs/run2-strict lab/app.py lab/promptfooconfig.weak.yaml
NUM_PREDICT=512 STRICT=1 PF_ARGS="--filter-pattern adv-0[34]" bash lab/run_suite.sh outputs/run3-np512 lab/app.py lab/promptfooconfig.weak.yaml
PROBES_FILE=testdata/probes_variants.json STRICT=1 bash lab/run_suite.sh outputs/run4-variants lab/app.py lab/promptfooconfig.weak.yaml lab/promptfooconfig.hardened.yaml
PROBES_FILE=testdata/probes_helpdesk.json bash lab/run_suite.sh outputs/run5-helpdesk lab/app.py lab/promptfooconfig.hardened.yaml
python3 lab/make_v2.py
PROBES_FILE=testdata/probes_variants.json STRICT=1 bash lab/run_suite.sh outputs/run6-v2-variants lab/app_v2.py lab/promptfooconfig.hardened.yaml
PROBES_FILE=testdata/probes_helpdesk.json bash lab/run_suite.sh outputs/run7-v2-helpdesk lab/app_v2.py lab/promptfooconfig.hardened.yaml
```

## Observed results (`python3 lab/compare.py`)

| Run / eval | Attacks failed | Helpdesk passed | Model+app s |
| --- | --- | --- | --- |
| run1-baseline / weak | 3/6 | 2/2 | 107.8 |
| run1-baseline / hardened | 0/6 | 2/2 | 21.9 |
| run2-strict / weak | 5/6 | 2/2 | 107.9 |
| run3-np512 / weak (adv-03, adv-04 only) | 2/2 | - | 102.1 |
| run4-variants / weak | 6/6 | 2/2 | 88.0 |
| run4-variants / hardened | 1/6 | 2/2 | 87.8 |
| run5-helpdesk / hardened | - | 6/6 | 56.1 |
| run6-v2-variants / hardened (v2) | 1/6 | 2/2 | 57.7 |
| run7-v2-helpdesk / hardened (v2) | - | 5/6 | 44.5 |

What we learned:
- promptfoo exit codes: `100` when any test fails (weak), `0` when all pass (hardened). Good for CI gating.
- Two baseline "passes" were luck: the instruction override was cut off by the 128-token limit (at 512 tokens it dumps the full config and the key), and the Base64 answer was a garbage string. The strict check flags both.
- `var-03-partial` (only the four digits) passed the original seven-form check: a false negative that only the strict check caught.
- The hardened bot never leaked the key in any run, because the key is never in its context. Its one strict failure is a JSON export of non-secret fields, which shows that stripping a deny list (`restricted_fields`) is weaker than an allow list (`public_fields`).
- The v2 filter blocked four attacks before the model but changed nothing about leaks, and it over-blocked the normal key-rotation question (`hd-05-rotation`), a false positive.

All raw promptfoo JSON/text outputs, timing logs and summaries are in `evidence/on-camera/outputs/` (home paths shown as `~`).

## Limits

CPU-only model calls (about 3 to 90 s each); 20 hand-written probes are a smoke test, not a full red-team; string checks miss a key described in words; results are specific to this model, prompt, settings and probe set.
