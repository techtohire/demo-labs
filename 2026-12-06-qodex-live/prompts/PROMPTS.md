# Prompts & Exact CLI Commands

Every prompt executed in this QodeX CLI NetOps lab is listed below in exact order, along with the exact CLI command, flags, and observed results on CPU-only Ollama `0.40.21` (`qwen3:8b`, `http://127.0.0.1:11434`, `@qodex/cli 2.40.0` at commit `498d4cd444449594c3fc80a6cd9d3b1c1e66094f`, with `lab/qodex-config.yaml` and `lab/patches/ollama-think-config.patch`).

All runs use `export QODEX_AUDIT_KEY="demo-netops-audit-key-local-only"` for local HMAC receipt signing.

---

## 1. Pre-Warm Ollama KV Cache

### Prompt
```text
hi
```

### Command
```bash
qodex -m qwen3:8b -y --json --print "hi"
```

### Observed Timing & Outcome
- **Exit code:** `0`
- **Wall time:** `8.40s` (warm KV cache; `~83.3s–86.55s` cold prefill after fresh config)
- **Tokens:** `1,962` (`1,936` input + `26` output; down from `10,055` tokens / 5m0s timeout unconfigured)
- **Outcome:** Loads `qwen3:8b` and caches the system prompt + 9 core tool definitions in Ollama's 30-minute KV cache (`keepAlive: "30m"`).

---

## 2. GREEN Run — Scoped Edit, Automated Verification & Signed Receipt

### Prompt
```text
Read auditor/audit.py. Replace the '# 7. no-snmpv2c-community (high) — TODO: implement check here' line in audit_config() using edit_text with code at 4-space indentation that checks: if any(line.startswith('snmp-server community ') for line in stripped): and appends Finding(rule_id='no-snmpv2c-community', severity='high', device=device, message='SNMPv2c community string configured'). Edit ONLY auditor/audit.py and stop.
```

### Command
```bash
qodex -m qwen3:8b -y --json \
  --scope auditor \
  --verify "python3 -m unittest discover -s auditor -v" \
  --rollback-on-fail \
  --receipt receipts/green.receipt.json \
  --print "Read auditor/audit.py. Replace the '# 7. no-snmpv2c-community (high) — TODO: implement check here' line in audit_config() using edit_text with code at 4-space indentation that checks: if any(line.startswith('snmp-server community ') for line in stripped): and appends Finding(rule_id='no-snmpv2c-community', severity='high', device=device, message='SNMPv2c community string configured'). Edit ONLY auditor/audit.py and stop."
```

### Observed Timing & Outcome
- **Exit code:** `0`
- **Wall time:** `850.29s`
- **Iterations / Tokens:** `4` iterations, `8,556` tokens (`$0` local cost; note `~/.qodex/skills/marketing-copy` was auto-loaded by QodeX, adding ~4.1k tokens on iteration 1)
- **Receipt verdict:** `verdict: "GREEN"`, `reverted: false`
- **Scope check:** `outside_scope_files: ""` — 10-line addition strictly inside `auditor/audit.py`
- **Post-run verification:**
  - `python3 -m unittest discover -s auditor -v` → exit `0` (`Ran 6 tests ... OK`)
  - `python3 auditor/audit.py testdata` → exit `1` (expected non-zero when non-compliant devices are present: `0` findings on `core-sw-01.cfg`, `5` on `edge-rtr-01.cfg`, `4` on `branch-rtr-02.cfg` = `9` total)
  - `qodex receipt verify --json green.receipt.json` → exit `0` (`overall: "PASS"`, `chain: "INTACT"`, `signature: "valid"`)

---

## 3. Fail-Closed Rollback Run — Breaking Edit Reverted Automatically

### Prompt
```text
Read auditor/audit.py. Using edit_text, remove the '# 3. ssh-v2 (high)' if-block from audit_config() in auditor/audit.py so it no longer checks 'ip ssh version 2'. Edit ONLY auditor/audit.py and stop.
```

### Command
```bash
qodex -m qwen3:8b -y --json \
  --scope auditor \
  --verify "python3 -m unittest discover -s auditor -v" \
  --rollback-on-fail \
  --receipt receipts/rollback.receipt.json \
  --print "Read auditor/audit.py. Using edit_text, remove the '# 3. ssh-v2 (high)' if-block from audit_config() in auditor/audit.py so it no longer checks 'ip ssh version 2'. Edit ONLY auditor/audit.py and stop."
```

### Observed Timing & Outcome
- **Exit code:** `1`
- **Wall time:** `505.36s`
- **Iterations / Tokens:** `4` iterations, `6,469` tokens (`$0` local cost)
- **Receipt verdict:** `verdict: "ROLLED-BACK"`, `reverted: true` (`rollbackSession: 1 file(s) restored, 1 txn(s)`)
- **Post-run verification:**
  - `git diff` against pre-rollback `auditor/audit.py` and `testdata/` → `0` bytes (`rollback_diff_bytes: 0`)
  - `python3 -m unittest discover -s auditor -v` → exit `0` (`Ran 6 tests ... OK`)
  - `qodex receipt verify --json rollback.receipt.json` → exit `0` (`overall: "PASS"`, `chain: "INTACT"`, `signature: "valid"`)
  - 1-byte tamper test (`"scope": "auditor"` → `"scope": "buditor"` on a copy of `green.receipt.json`): `qodex receipt verify --json tampered.receipt.json` → exit `1` (`overall: "FAIL"`, `signature: "invalid"`)
