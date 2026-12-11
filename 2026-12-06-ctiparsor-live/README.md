# CTIParsor Live-Lab Demo

Offline, defensive-only Cyber Threat Intelligence (CTI) engineering lab demonstrating [CTIParsor](https://github.com/Stixaly/CTIParsor) v1.0.0 inside an isolated Ubuntu 24.04 lab VM.

CTIParsor converts unstructured threat-intelligence reports into validated STIX 2.1 bundles with MITRE ATT&CK mapping, optional local-LLM enrichment, evidence-backed relationship and TTP verification, and a fail-closed CI guardrail.

- **Upstream repository:** https://github.com/Stixaly/CTIParsor
- **Scope & safety:** Defensive-only offline CTI engineering using a completely fictional threat advisory (`lab/fixtures/fictional_advisory.md`) with RFC 5737 documentation IPv4 addresses (`192.0.2.44`, `198.51.100.77`, `203.0.113.19`), RFC 2606 example domains (`c2.example.net`, `updates.example.org`, `telemetry.example.com`), a fictional threat actor (`UNC-9901` / `CopperLoom`), a fictional malware family (`FrostBeacon`), and a fictional CVE (`CVE-2099-0001`). No cloud API keys and no real threat data are used.

---

## Pinned Versions

All versions below are recorded in `evidence/versions.txt` and pinned in `lab/requirements.txt`:

| Component | Pinned Version / Digest |
| --- | --- |
| CTIParsor release | `1.0.0` (`https://github.com/Stixaly/CTIParsor/releases/download/v1.0.0/ctiparsor-1.0.0.tar.gz`) |
| CTIParsor container image | `ghcr.io/stixaly/ctiparsor@sha256:93fc081530d1f7f014221935ffb05ba2ecf3fa166e4de6af483806c5621af28d` |
| Container Python | `Python 3.14.10` |
| Docker | `29.10.1` (`build c48360f`) |
| Docker Compose | `v5.8.1` |
| Ollama | `0.40.21` |
| Local LLM model | `qwen3:8b` (`500a1f067a9f`, `5.2 GB`, CPU-only on `http://127.0.0.1:11434`) |

Key pinned Python packages inside the CTIParsor container image (`lab/requirements.txt`):

- `fastapi==0.141.1`
- `openai==2.54.0`
- `pydantic==2.13.5`
- `pydantic_core==2.46.5`
- `spacy==3.8.16`
- `spacy-legacy==3.0.12`
- `spacy-loggers==1.0.5`
- `stix2==3.0.2`
- `stix2-patterns==2.1.2`
- `stix2-validator==3.3.1`
- `uvicorn==0.54.0`

### Disclosed Local Patch

No upstream source is vendored or copied into this repository. One small patch is kept in `lab/patches/ollama-reasoning-effort.patch`:

- **Why:** Upstream `pipeline/stage3_llm.py` calls Ollama via `/v1/chat/completions` without a thinking-off parameter for `ollama`, which causes `qwen3:8b` on CPU to spend its output token budget on internal reasoning.
- **What it does:** Adds an optional `OLLAMA_REASONING_EFFORT` environment variable (set to `none` in the lab) passed via `extra_body={"reasoning_effort": "none"}`.
- **How it is applied:** `lab/run_demo.sh` copies `pipeline/stage3_llm.py` out of the unpacked release archive, applies `lab/patches/ollama-reasoning-effort.patch` to the copy, and bind-mounts the patched copy read-only into `/app/pipeline/stage3_llm.py:ro` without modifying the upstream archive.

---

## Install Steps Used

CTIParsor v1.0.0 is distributed via official release archive and Docker Compose / GHCR container image (ADR-0054; not published to PyPI or npm). Inside the Ubuntu 24.04 lab VM:

1. Download and verify the official v1.0.0 release archive and `SHA256SUMS`:
   ```bash
   version=1.0.0
   digest=sha256:93fc081530d1f7f014221935ffb05ba2ecf3fa166e4de6af483806c5621af28d
   curl -fsSLO "https://github.com/Stixaly/CTIParsor/releases/download/v${version}/ctiparsor-${version}.tar.gz"
   curl -fsSLO "https://github.com/Stixaly/CTIParsor/releases/download/v${version}/SHA256SUMS"
   sha256sum -c --ignore-missing SHA256SUMS
   tar xzf "ctiparsor-${version}.tar.gz"
   ```
2. Initialize `.env` with `setup.sh` and pin `CTI_IMAGE`:
   ```bash
   cd "ctiparsor-${version}"
   bash setup.sh < /dev/null
   echo "CTI_IMAGE=ghcr.io/stixaly/ctiparsor@${digest}" >> .env
   ```
3. Pull the pinned container image and create the named state/cache volumes:
   ```bash
   docker pull "ghcr.io/stixaly/ctiparsor@${digest}"
   docker volume create ctiparsor_cti-state
   docker volume create ctiparsor_cti-cache
   ```

For the exact ordered shell commands with rough durations to reproduce the clean install on camera in a fresh `~/cti-lab`, see `lab/ONCAMERA.md`.

---

## How to Run

### End-to-End Lab Demo (`lab/run_demo.sh`)

Run inside the Ubuntu 24.04 lab VM (with `lab/fixtures/fictional_advisory.md` and `lab/patches/ollama-reasoning-effort.patch` alongside the script):

```bash
bash lab/run_demo.sh
```

`lab/run_demo.sh` performs four stages end to end:
1. Installs CTIParsor v1.0.0 from the official release archive (idempotent), pulls the pinned GHCR image, applies the disclosed 3-line patch to a separate copy of `pipeline/stage3_llm.py`, and records exact versions to `out/versions.txt`.
2. Runs CTIParsor in **deterministic no-LLM mode** (`--no-llm --policy none --disable-stage 2f`) to produce `out/nollm_bundle.json`.
3. Runs CTIParsor with **local Ollama `qwen3:8b` enrichment** (`LLM_PROVIDER=ollama`, `OLLAMA_REASONING_EFFORT=none`, `LLM_MAX_OUTPUT_TOKENS=1024`, `ENABLE_STIX_VERIFICATION=true`, `ENABLE_TTP_VERIFICATION=true`, `TTP_MODE=select`, `--require-stage 3`) to produce `out/ollama_bundle.json`.
4. Demonstrates the **fail-closed CI guardrail** (`--no-llm --require-stage 3`), verifying a non-zero exit code and confirming no bundle is written.

### Automated Verification Checks (`tests/run_checks.sh`)

Run inside the Ubuntu 24.04 lab VM after `lab/run_demo.sh`:

```bash
bash tests/run_checks.sh
```

The check script validates pinned versions, live `stix2_validator` STIX 2.1 compliance on both bundles, object counts, Stage 3d/3f evidence metrics, recorded and live fail-closed CI guardrail behavior, and strict RFC 5737 / privacy hygiene.

---

## Observed Results

All values below come directly from `evidence/summary.json`, `evidence/nollm_run.log`, `evidence/ollama_run.log`, `evidence/ci_guardrail_fail.log`, `evidence/ci_guardrail_result.txt`, and `evidence/checks_output.txt`.

### 1. Deterministic No-LLM vs Local Ollama `qwen3:8b` Comparison

| Metric | Deterministic (`--no-llm`) | Local Ollama `qwen3:8b` (`--require-stage 3`) |
| --- | --- | --- |
| Exit code | `0` | `0` (CI guardrail PASS) |
| Total elapsed time | `34s` | `686s` (~11m 26s; Stage 3 = `652s`, 3 provider calls) |
| STIX 2.1 validation | Valid (`valid=1, unverified=0, warnings=52`) | Valid (`valid=1, unverified=0, warnings=64`) |
| Total STIX objects | `42` | `49` (`+7`) |
| `threat-actor` | `0` | `2` (`UNC-9901`, `CopperLoom`) |
| `malware` | `0` | `1` (`FrostBeacon`) |
| `attack-pattern` | `3` (`T1190`, `T1557.001`, `T1583.001`) | `6` (`T1016`, `T1497.001`, `T1018`, `T1027`, `T1021.002`, `T1559.001`) |
| `indicator` | `10` (of `13` regex/defang IoCs) | `10` (of `13` regex/defang IoCs) |
| `relationship` | `10` | `11` |
| `file` | `6` | `6` |
| `ipv4-addr` | `3` (`192.0.2.44`, `198.51.100.77`, `203.0.113.19`) | `3` (`192.0.2.44`, `198.51.100.77`, `203.0.113.19`) |
| `domain-name` | `2` | `2` |
| `identity` | `2` | `2` |
| `artifact` / `email-addr` / `marking-definition` / `report` / `url` / `vulnerability` | `1` each | `1` each |

### 2. Evidence-Stage Verification & TTP Rejection

- **Stage 3d (relationship self-verification):** Verified `2/2` extracted relationships (`0` refuted, `0` held for review).
- **Stage 3f (TTP verification in `TTP_MODE=select`):** Evaluated 40 semantic candidates plus LLM proposals against verbatim quotes in the source advisory. Accepted **6** grounded ATT&CK techniques (`T1016`, `T1497.001`, `T1018`, `T1027`, `T1021.002`, `T1559.001`) and **rejected 5** ungrounded TTP claims (`ok=1, unparsed=0, failed=0, rejected=5`).
- In deterministic no-LLM mode, Stage 2c explicitly logs a warning that offline semantic fallback produces unvalidated matches (`[Stage 2c] offline fallback (select mode without an LLM): unvalidated semantic matches, less reliable`).

### 3. Fail-Closed CI Guardrail (`--require-stage 3`)

- **Pass case (Ollama `qwen3:8b` enabled):** Exit code `0`, validated STIX 2.1 bundle written (`evidence/ollama_bundle.json`).
- **Fail case (`--no-llm --require-stage 3`):** Exit code `1` in `32s`, logged `[ERREUR] stage 3 (LLM enrichment) was required but skipped: disabled`, and wrote **no** output bundle (`ci_fail_bundle.json` absent).

### 4. Automated Checks (`tests/run_checks.sh`)

- Result (`evidence/checks_output.txt`): **`PASS=18 FAIL=0`** (exit code `0`), including live `stix2_validator` checks on both bundles, live fail-closed CI guardrail probe, pinned dependency verification, and RFC 5737 hygiene verification.

---

## Limits & Notes

- **CPU-only local LLM latency:** Running `qwen3:8b` on CPU inside the lab VM took `686s` (`652s` in Stage 3 across 3 Ollama calls) for a single 2,833-character chunk, even with `OLLAMA_REASONING_EFFORT=none` and `LLM_MAX_OUTPUT_TOKENS=1024`.
- **Output-token ceiling on initial extraction:** Call 1 hit `LLM_MAX_OUTPUT_TOKENS=1024` (`provider_at_ceiling=1`); CTIParsor salvaged complete JSON array items cleanly and proceeded through Stage 3d and Stage 3f without failing.
- **Database-less CLI mode:** The lab runs with `--policy none` and `--disable-stage 2f` (no PostgreSQL relationship policy DB and no external CVE lookup) to keep the demo offline and self-contained.
- **Validation warnings:** `stix2-validator` reports best-practice UUIDv5 ID warnings (`52` in no-LLM, `64` in Ollama) because CTIParsor generates deterministic UUIDv5 IDs; both bundles pass STIX 2.1 schema validation (`valid=1, unverified=0`).
- **Fictional scope:** All indicators, actors, malware names, and behaviors in `lab/fixtures/fictional_advisory.md` are synthetic and strictly for defensive offline lab testing.

## On-Camera Run (`evidence/on-camera-run/`)

A second, fresh install was recorded in a clean `~/cti-lab` on the same lab VM, following `lab/ONCAMERA.md`.

- No-LLM run: 42 objects, real 52.6 s (includes first-run NLP model download).
- Ollama `qwen3:8b` run: 49 objects, real 15 m 21 s (Stage 3: 892 s); Stage 3d 1 relationship verified (UNC-9901 related-to FrostBeacon); Stage 3f rejected 7 proposed techniques.
- Kept techniques: T1016, T1497.001, T1018, T1027, T1021.002, T1559.001. Only T1027 (encoded PowerShell) is supported by the advisory; T1021.002 contradicts the advisory's "no lateral movement" statement. Techniques the advisory does describe (T1566 phishing link, T1059 PowerShell, T1053 cron, T1071 HTTPS/DNS C2) are missing from both bundles. UNC-9901 and its alias CopperLoom came out as two separate threat-actor objects.
- Both bundles pass `stix2_validator`; the `--no-llm --require-stage 3` guardrail exits 1 and writes no bundle.

Treat technique tags from automated parsing as suggestions for analyst review.
