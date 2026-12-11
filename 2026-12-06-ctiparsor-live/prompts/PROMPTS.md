# Prompts Used in Order

This document records every prompt used during the CTIParsor v1.0.0 live-lab demo in execution order, grounded directly in `BRIEF.md`, `lab/fixtures/fictional_advisory.md`, `lab/run_demo.sh`, and `evidence/ollama_run.log`.

---

## 1. Lab & Demo Task Prompt

The lab was designed around the following defensive-only offline CTI engineering objective (`BRIEF.md`):

> Offline CTI engineering for a SOC: a FICTIONAL threat advisory (RFC 5737 IPs, made-up domains like example.net, fake malware name) is parsed into STIX 2.1, first in deterministic no-LLM mode, then enriched by local `qwen3:8b`. Show the object counts and validation, any LLM TTP claims the evidence stage rejects, and the fail-closed CI guardrail (`--require-stage 3`). Defensive only.

---

## 2. Fictional Threat Advisory Input (`lab/fixtures/fictional_advisory.md`)

This 2,833-character fictional advisory (ingested as 1 chunk, `max_chars=3000`) was passed to CTIParsor in both deterministic no-LLM mode and local Ollama `qwen3:8b` enriched mode:

```markdown
# Fictional SOC Threat Advisory: UNC-9901 (CopperLoom) FrostBeacon Campaign

**Notice:** This is a completely fictional, defensive-only threat advisory created for offline SOC training using RFC 5737 documentation addresses and RFC 2606 example domains.

## Summary
In November 2026, SOC analysts investigated a fictional intrusion attributed to **UNC-9901** (also tracked as **CopperLoom**) targeting the energy and manufacturing sectors in North America. The actor delivered the **FrostBeacon** loader via spearphishing emails containing a malicious link and established persistent command-and-control (C2) channels over HTTPS and DNS.

## Malware Analysis & Observed Behaviors
1. **Initial Delivery:** Targeted employees received phishing emails from `billing-alert[at]updates.example.org` directing them to `hxxps://updates[.]example[.]org/api/v1/stage2.bin`.
2. **Execution:** Upon retrieval, a launcher script executed an encoded PowerShell command that wrote the **FrostBeacon** binary to `/opt/frostbeacon/updater` and launched it in memory.
3. **Persistence:** FrostBeacon installed a recurring scheduled task via `/etc/cron.d/frostbeacon-sync` to restart the implant every 15 minutes after reboot.
4. **Command and Control:** The implant beaconed over HTTPS to `c2.example.net` (`198.51.100[.]77`) and used periodic DNS TXT queries to `telemetry.example.com` (`203.0.113.19`) as a fallback channel. Initial staging traffic was observed from `192.0.2.44`.

## Vulnerabilities
Analysts observed attempts to exploit **CVE-2099-0001** (fictional remote parsing flaw) on an internet-facing edge gateway during reconnaissance, though initial access succeeded via phishing.

## Indicators of Compromise (IoCs)
- **IPv4 (RFC 5737):** `192.0.2.44`, `198.51.100[.]77`, `203.0.113.19`
- **Domains (RFC 2606):** `c2.example.net`, `updates.example.org`, `telemetry.example.com`
- **URL:** `hxxps://updates[.]example[.]org/api/v1/stage2.bin`
- **Email:** `billing-alert[at]updates.example.org`
- **SHA-256 (FrostBeacon loader, synthetic):** `a76655681e2aa75e340f58c326dcf733b6bc6390a1f58a6c61bc863e192d5c36`
- **SHA-256 (FrostBeacon payload, synthetic):** `6df15fc85128b45b49f95bd1640850f84a319ab11275f80292d273978b98caaf`
- **MD5 (FrostBeacon loader, synthetic):** `e849b682c87efc470b9aaa123e5c52d1`
- **File Paths:** `/opt/frostbeacon/updater`, `/etc/cron.d/frostbeacon-sync`

## Attribution & Scope Boundaries
Evidence links this activity to **UNC-9901 / CopperLoom** based on FrostBeacon beacon headers. Telemetry review confirmed that the actor did **not** perform credential dumping, lateral movement, or ransomware file encryption before containment.

## Defensive Recommendations
Block the listed documentation IPs and example domains in lab detection rules, alert on encoded PowerShell execution, and audit scheduled tasks under `/etc/cron.d/`.
```

---

## 3. Ordered Ollama `qwen3:8b` Prompts Sent by CTIParsor v1.0.0

During the enriched run (`evidence/ollama_run.log`), CTIParsor v1.0.0 made **3 sequential HTTP calls** (`provider_calls=3`, total Stage 3 elapsed `652s`) to local Ollama at `http://127.0.0.1:11434/v1/chat/completions` with:

- `model`: `qwen3:8b`
- `temperature`: `0`
- `seed`: `13`
- `max_tokens`: `1024`
- `extra_body`: `{"reasoning_effort": "none"}` (enabled via `lab/patches/ollama-reasoning-effort.patch`)

No custom prompts were injected by our wrapper scripts; all three prompts are CTIParsor v1.0.0's built-in pipeline prompts from upstream `https://github.com/Stixaly/CTIParsor`:

### Call 1 — Stage 3 Structured CTI Extraction (`pipeline/stage3_llm.py`)
- **Upstream templates:** `_SYSTEM_PROMPT` (combined with CTIParsor's spotlight prompt-injection guardrail rule) + `_USER_PROMPT_TEMPLATE` populated with the 2,831-character advisory excerpt.
- **Task:** Extract structured CTI entities (threat actors, malware, tools) and STIX relationships from the report excerpt as JSON.
- **Observed execution (`evidence/ollama_run.log`):**
  - Started `08:16:43`, completed `08:23:35` (~`412s`).
  - Hit the `1024`-token output ceiling (`provider_at_ceiling=1`); CTIParsor salvaged complete JSON array items cleanly (`extraction_ok=1`).
  - Extracted: `2` threat actors (`UNC-9901`, `CopperLoom`), `1` malware (`FrostBeacon`), `0` tools, `2` relationships.

### Call 2 — Stage 3d Relationship Self-Verification (`pipeline/stage3d_verify.py`)
- **Upstream templates:** Stage 3d relationship verification prompt (`ENABLE_STIX_VERIFICATION=true`).
- **Task:** Receives the original text chunk and the numbered list of extracted relationships; must quote the exact verbatim sentence from the source text supporting each relationship claim, or mark it unverified so unsupported claims are discarded or held for analyst review.
- **Observed execution (`evidence/ollama_run.log`):**
  - Started `08:23:35`, completed `08:24:01` (~`26s`).
  - Result: `2/2 relationships verified, 0 refuted, 0 held for review`.

### Call 3 — Stage 3f TTP Selection & Evidence Verification (`pipeline/stage3f_ttp_select.py`)
- **Upstream templates:** Stage 3f select-mode TTP verification prompt (`ENABLE_TTP_VERIFICATION=true`, `TTP_MODE=select`).
- **Task:** Receives the source passage plus `40` semantic TTP candidates (from Stage 2c `all-MiniLM-L6-v2` retrieval) and Stage 3 proposals. Must select only the MITRE ATT&CK techniques that the passage explicitly shows being used, paired with an exact verbatim quote (`TTP_SELECT_MIN_QUOTE_WORDS=3`). Deterministic code then validates JSON structure, candidate membership, and verbatim quote presence in the chunk.
- **Observed execution (`evidence/ollama_run.log`):**
  - Started `08:24:01`, completed `08:27:35` (~`214s`).
  - Result: `ok=1, unparsed=0, failed=0, rejected=5, truncated=0, at_ceiling=0`.
  - Accepted **6** grounded ATT&CK techniques: `T1016` (System Network Configuration Discovery), `T1497.001` (System Checks), `T1018` (Remote System Discovery), `T1027` (Obfuscated Files or Information), `T1021.002` (SMB/Windows Admin Shares), `T1559.001` (Component Object Model).
  - Rejected **5** ungrounded TTP claims that failed verbatim evidence checks.
