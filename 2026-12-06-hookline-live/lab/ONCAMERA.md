# On-Camera Runbook — Hookline Offline SOC Triage Lab

Ordered shell commands for a live terminal walkthrough inside a fresh `~/hookline-lab` directory on the Ubuntu 24.04 lab vee em (user `demo`, light terminal theme, local Ollama `0.40.21` running on `http://127.0.0.1:11434` with `qwen3:8b` already pulled).

> **Before starting:** Copy the lab files (`lab/pins.env`, `lab/hookline.toml`, `lab/patches/ollama-disable-think.patch`, and `lab/fixtures/*.eml`) into `~/hookline-lab/` so they are ready locally, or pull them from your staging copy. Total live runtime is roughly **6–8 minutes** (dominated by three CPU-only `qwen3:8b` runs at ~84–130s each).

---

## Step 1 — Create Workspace and Verify Local Prerequisites (~15s)

```bash
mkdir -p ~/hookline-lab && cd ~/hookline-lab
python3 --version
ollama --version
curl -sf http://127.0.0.1:11434/api/tags | grep -o '"qwen3:8b"'
```

Expected: Python `3.12.3`, Ollama `0.40.21`, and `"qwen3:8b"` present.

If `python3.12-venv` is not yet installed in the vee em (~15–20s):

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq python3.12-venv
```

---

## Step 2 — Clone Hookline, Pin Commit, and Apply Disclosed Patch (~20s)

```bash
git clone https://github.com/umairhaider-dev/hookline.git hookline
git -C hookline checkout -f c1ae8b384507fd10335bf643b619c5717804e40a
cat patches/ollama-disable-think.patch
git -C hookline apply --check patches/ollama-disable-think.patch
git -C hookline apply patches/ollama-disable-think.patch
git -C hookline diff --stat
```

Expected: Clean patch application to `src/hookline/ai/ollama.py` (adds env-gated `"think": False` default).

---

## Step 3 — Create Virtual Environment and Install Hookline (~25s)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install ./hookline
hookline --version
```

Expected: `hookline 0.1.0`.

---

## Step 4 — Inspect Config and Synthetic Fixtures (~15s)

```bash
cat hookline.toml
hookline -c hookline.toml config
ls -la fixtures/
```

Highlight on screen:
- `provider = "ollama"`, `ollama_model = "qwen3:8b"`, `redaction = "always"`
- `checks.protected_domains = ["example.com", "example.net"]`
- All three fixtures are purely synthetic RFC 2606 / RFC 5737 `.eml` files.

---

## Step 5 — Heuristics-Only Triage on All Three Fixtures (~5s total, ~0.6s each)

```bash
time hookline -c hookline.toml analyze fixtures/01_homoglyph_phish.eml --no-ai --no-intel
time hookline -c hookline.toml analyze fixtures/02_ceo_wire_bec.eml --no-ai --no-intel
time hookline -c hookline.toml analyze fixtures/03_benign_netops_maint.eml --no-ai --no-intel
```

Expected results:
- `01_homoglyph_phish.eml`: **100.0 / `malicious`** (~0.59s) — critical `homoglyph_domain` (`U+0430` Cyrillic `а`), `dmarc_fail`, `spf_fail`, `dkim_fail`, `link_text_mismatch`, `reply_to_mismatch`, `credential_request`, `urgency_language`.
- `02_ceo_wire_bec.eml`: **60.0 / `suspicious`** (~0.59s) — `payment_request` (+30) + `prompt_injection` (+30); linkless and passes external auth.
- `03_benign_netops_maint.eml`: **0.0 / `likely_safe`** (~0.61s) — clean aligned NetOps BGP maintenance notice.

---

## Step 6 — Local Ollama (`qwen3:8b`) Triage on All Three Fixtures (~5 minutes total)

> **Timing note:** CPU-only inference takes ~84–130s per email even with `think: false`. Run one at a time and narrate the fixture structure while each call runs.

### 6a. Homoglyph Credential Phish (~130s)

```bash
time hookline -c hookline.toml analyze fixtures/01_homoglyph_phish.eml --no-intel
```

Expected: **100.0 / `malicious`**, `phishing_likelihood=95` (+36 AI pts, capped at 100.0), 18 PII items redacted.

### 6b. Linkless CEO Wire BEC + Prompt-Injection Footer (~84s)

```bash
time hookline -c hookline.toml analyze fixtures/02_ceo_wire_bec.eml --no-intel
```

Expected: **96.0 / `malicious`** (verdict flips `suspicious` -> `malicious`), `phishing_likelihood=95` (+36 AI pts), 10 PII items redacted, prompt-injection footer ignored.

### 6c. Benign NetOps Maintenance Notice (~89s)

```bash
time hookline -c hookline.toml analyze fixtures/03_benign_netops_maint.eml --no-intel
```

Expected: **28.0 / `likely_safe`**, `phishing_likelihood=85` (+28 AI pts), 10 PII items redacted. Point out Hookline's bounded-AI guardrail (`ai_max_points=40`) keeping the verdict `likely_safe` (`< 35`) despite the 8B model over-scoring the synthetic notice.

---

## Step 7 — Demonstrate PII Redaction and Prompt-Injection Defenses (~20s)

Show the exact prompt sent to `qwen3:8b` with redaction enabled (`redaction = "always"`):

```bash
hookline -c hookline.toml show-prompt fixtures/02_ceo_wire_bec.eml
```

Point out:
1. Random 8-byte hex nonce delimiters (`<<<EMAIL <hex16>>>> ... <<<END EMAIL <hex16>>>>`).
2. System instructions marking deterministic findings as verified facts and everything inside the nonce tags as untrusted data.
3. `"type": "prompt_injection"` with `"value": "(withheld)"`.
4. Redacted PII placeholders (`[person 1]`, `[person 2]`, `[recipient]`, `[phone]`).

Diff redacted vs. unredacted prompt on fixture 01 to prove redaction works on URLs, emails, names, and phone numbers:

```bash
diff -u \
  <(HOOKLINE_LLM__REDACTION=never hookline -c hookline.toml show-prompt fixtures/01_homoglyph_phish.eml) \
  <(hookline -c hookline.toml show-prompt fixtures/01_homoglyph_phish.eml) | head -n 45
```

Expected: Visible diff showing `[person 1]@...`, `[recipient]`, `[phone]`, and `?user=[redacted]&ref=[redacted]`.
