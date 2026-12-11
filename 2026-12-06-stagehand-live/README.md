# Stagehand NetOps Firewall Audit Live Lab

Automated, privacy-preserving firewall rule auditing using [Stagehand](https://github.com/browserbase/stagehand) (official Python SDK from PyPI), local Google Chrome, and local Ollama (`qwen3:8b`, CPU-only, thinking disabled, zero cloud API keys).

> **Lab Target Only:** Every component in this lab binds strictly to `127.0.0.1` inside the Ubuntu 24.04 lab vee em and uses 100% synthetic firewall fixtures with RFC 5737 documentation (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and RFC 1918 private lab (`10.10.0.0/24`, `10.20.0.0/24`, `10.30.0.0/24`) subnets. Never target third-party or public systems.

## What Stagehand Is

[Stagehand](https://github.com/browserbase/stagehand) is an open-source AI browser-automation framework that layers natural-language primitives (`observe`, `act`, `extract`) on top of deterministic Chromium browser control over Chrome DevTools Protocol (CDP).

In this NetOps lab, Stagehand:
1. Uses `observe()` on a synthetic light-theme firewall admin login page (`http://127.0.0.1:18080/login`) to discover the username, password, and submit selectors **without ever sending the password to the LLM**.
2. Deterministically fills the synthetic credentials locally via Stagehand's `page.locator(selector).fill(...)` API and clicks Sign In.
3. Uses `extract()` with strict Pydantic schemas (`NatRulesTable`, `FirewallRulesTable`) scoped to `#nat-rules-table` and `#firewall-rules-table` to export both tables to CSV (`out/nat_rules.csv`, `out/firewall_rules.csv`).
4. Verifies 100% byte-for-byte CSV parity against the ground-truth fixtures (`lab/fixtures/expected_nat.csv`, `lab/fixtures/expected_firewall.csv`) and records every outbound Ollama request in `out/ollama_audit.jsonl`.

## Pinned Versions (Observed)

Recorded from `evidence/versions.txt` and pinned in `lab/requirements.txt` (official upstream PyPI install; no vendored upstream source; no patches in `lab/patches/` were required):

| Component | Exact Version |
| --- | --- |
| Upstream Stagehand | `stagehand==4.5.0` ([github.com/browserbase/stagehand](https://github.com/browserbase/stagehand)) |
| Pydantic | `pydantic==2.14.4` (`pydantic_core==2.50.5`) |
| HTTPX | `httpx==0.29.0` |
| Browserbase SDK | `browserbase==1.29.0` |
| WebSockets | `websockets==17.4` |
| Python | `3.12.3` |
| OS Kernel | `Linux 7.0.0-44-generic` (Ubuntu 24.04) |
| Local Chrome | `Google Chrome 158.0.8127.107` |
| Firefox (GUI view) | `Mozilla Firefox 155.0.1` |
| Ollama | `ollama version is 0.40.21` |
| Local Model | `qwen3:8b` (`8.2B`, `Q4_K_M`, digest `500a1f067a9f782620b`) |

Full Python dependency pins are in `lab/requirements.txt`.

## Install Steps Used

All installation runs inside the Ubuntu 24.04 lab vee em:

1. **Install `python3.12-venv`:**
   ```bash
   sudo apt-get update
   sudo apt-get install -y python3.12-venv
   ```
2. **Install official Google Chrome `.deb` (do NOT use Ubuntu's Snap `chromium-browser`):**
   On Ubuntu 24.04, `apt install chromium-browser` installs a Snap package whose AppArmor confinement blocks Stagehand's `--load-extension` and temporary profile flags. Install the official `.deb` package instead:
   ```bash
   curl -fsSL -o /tmp/google-chrome-stable_current_amd64.deb \
     https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
   sudo apt-get install -y /tmp/google-chrome-stable_current_amd64.deb
   rm -f /tmp/google-chrome-stable_current_amd64.deb
   ```
3. **Create a virtual environment and install pinned Stagehand from PyPI:**
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install -r lab/requirements.txt
   ```
4. **Verify local Ollama has `qwen3:8b` on `127.0.0.1:11434`:**
   ```bash
   curl -fsS http://127.0.0.1:11434/api/tags | grep -q '"qwen3:8b"'
   ```

## How to Run

From the lab root directory inside the vee em:

```bash
# Run the full end-to-end demo (starts synthetic GUI on 127.0.0.1:18080,
# runs Stagehand + Ollama audit, diffs CSV outputs against fixtures)
bash lab/run_demo.sh

# Run the 14-point verification suite against existing out/ artifacts
bash tests/run_checks.sh

# Or force a fresh end-to-end demo run before checking
bash tests/run_checks.sh --rerun
```

For step-by-step live operator instructions in a fresh `~/stagehand-lab` directory (including showing the light-theme firewall GUI in Firefox), see `lab/ONCAMERA.md`. For the exact prompts and schemas sent to Stagehand in execution order, see `prompts/PROMPTS.md`.

## What We Observed

All measurements below come directly from the captured run in `evidence/` (`evidence/timings.json`, `evidence/demo_run.log`, `evidence/ollama_audit.jsonl`, `evidence/checks_output.txt`).

### Per-Call Local LLM Timings (`qwen3:8b`, CPU-Only, `think=false`)

Total end-to-end wall time: **`293.009s`** (`293.01s`) across **5 Ollama calls** (`thinking_chars=0` and `password_leaked=false` on every call):

| Call # | Stage | Wall (s) | Prompt Eval (s) | Token Eval (s) | Tokens (In -> Out) | Request Bytes | Password Leaked |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `observe_login` | 19.284 | 0.221 | 18.811 | 653 -> 97 | 3,597 | `false` |
| 2 | `extract_nat` (extract) | 122.239 | 0.239 | 121.779 | 1,759 -> 493 | 5,380 | `false` |
| 3 | `extract_nat` (verify) | 2.920 | 0.239 | 2.348 | 841 -> 12 | 3,124 | `false` |
| 4 | `extract_firewall` (extract) | 143.809 | 0.246 | 143.274 | 1,882 -> 570 | 5,828 | `false` |
| 5 | `extract_firewall` (verify) | 2.951 | 0.231 | 2.360 | 970 -> 12 | 3,608 | `false` |

### Login Privacy Proof

- `observe()` returned three XPath selectors on `http://127.0.0.1:18080/login`:
  - Username: `xpath=/html[1]/body[1]/main[1]/section[1]/form[1]/div[1]/input[1]`
  - Password: `xpath=/html[1]/body[1]/main[1]/section[1]/form[1]/div[2]/input[1]`
  - Submit: `xpath=/html[1]/body[1]/main[1]/section[1]/form[1]/button[1]`
- Credentials were filled deterministically in Chromium via `page.locator(...).fill(...)`.
- `OllamaAuditClient` inspects every serialized outbound payload before posting to `http://127.0.0.1:11434/api/chat` and aborts on any secret match.
- Result: `password_sent_to_llm: false`, `password_leaked: false` on all 5 calls (`evidence/ollama_audit.jsonl`, `evidence/timings.json`).

### Exact CSV Extraction & Verification Results

- **NAT Rules (`evidence/nat_rules.csv`):** `5/5` rows, `header_match: true`, `exact_match: true` (0 diff lines vs `lab/fixtures/expected_nat.csv`).
- **Firewall Rules (`evidence/firewall_rules.csv`):** `6/6` rows, `header_match: true`, `exact_match: true` (0 diff lines vs `lab/fixtures/expected_firewall.csv`).
- **Verification Suite (`evidence/checks_output.txt`):** `SUMMARY: 14 passed, 0 failed`.

## Honest Limits

- **CPU-only inference latency:** On an 8-vCPU host without a GPU, `qwen3:8b` (`Q4_K_M`) generates structured JSON at roughly 4 tokens/second. Extracting 5 NAT rules took `122.24s` and 6 firewall rules took `143.81s`, bringing the full run to nearly 5 minutes (`293.01s`).
- **Two LLM calls per `extract()`:** Stagehand v4 performs an extraction call followed by a short verification call (~2.9s each here) for every `extract()` invocation.
- **Table & schema size:** Scoping `extract()` to the table locator (`#nat-rules-table`, `#firewall-rules-table`) and keeping fixtures to 5–6 rows keeps each prompt well inside Ollama's `num_ctx=4096` window (`1,759` and `1,882` prompt tokens). Real-world firewalls with hundreds of rules would require pagination, chunked extraction, or GPU-backed inference.
- **Ubuntu 24.04 Snap Chromium:** Snap Chromium breaks Stagehand's extension loading under AppArmor; a non-Snap Chrome/Chromium binary (such as official `google-chrome-stable`) is required.

## What Happened On Camera (video recording run)

The video run used these lab files on a fresh copy of the lab vee em (Chrome and Stagehand installed live). Results:

- **First take crashed (navigation race)**: `observe()` found the three login elements (51.27s), the script clicked Sign In, and `page.wait_for_selector("#nat-rules-table")` failed with `RPCError: -32000 Execution context was destroyed` because the click had started a page navigation. This did not happen in the rehearsal above. It is a browser-automation race, not a model error.
- **Fix**: `lab/patches/login-navigation-race.patch` adds `_wait_after_navigation()`, which retries `wait_for_selector` (up to 20 times, 0.5s apart) only when the page context was destroyed mid-call. It is used after the Sign In click and after the jump to `/firewall`. `lab/stagehand_audit.py` in this folder already has the patch applied (apply the patch to the original script with `patch -p1 < lab/patches/login-navigation-race.patch`).
- **Run 1 (patched, on camera)**: PASS. 5 LLM calls, `total_wall_seconds: 311.29`, `password_sent_to_llm: false`, NAT 5/5 and firewall 6/6 exact match. Evidence: `evidence/on-camera/run1-pass/`.
- **Run 2, drift test**: the fixture `lab/fixtures/firewall_rules.json` was edited so rule `FW-204` (SSH, mgmt -> dmz) had source `0.0.0.0/0` instead of `10.30.0.0/24`; the approved baseline CSV was left unchanged. The same audit returned `nat_exact=True firewall_exact=False`, `passed: false`, exit 1, in 343.70s. `diff` showed exactly one changed line (`FW-204 ... 10.30.0.0/24` -> `FW-204 ... 0.0.0.0/0`). The fixture was restored afterwards. Evidence: `evidence/on-camera/run2-drift/`.
- A search of every output file for the lab password found no hits; the only file containing it is `lab/fixtures/auth.json`.
- On-camera helpers: `lab/prewarm.sh` (loads `qwen3:8b` once with `num_ctx=4096`) and `lab/ffshow.sh` (shows the local lab page in Firefox with xdotool; drives only `127.0.0.1`).
