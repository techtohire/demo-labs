# On-Camera Operator Runbook — QodeX CLI NetOps Lab (`~/qodex-lab`)

All commands below run inside the Ubuntu 24.04 lab vee em (light terminal theme) against local Ollama (`http://127.0.0.1:11434`, `qwen3:8b`, CPU-only, no cloud API keys) using synthetic RFC 5737 Cisco IOS fixtures.

> **Recording Note:** All targets are local synthetic `.cfg` files inside `~/qodex-lab`. Never target external or production network devices.

---

## 1. Install QodeX CLI v2.40.0 & Apply CPU Thinking-Off Patch (~45s)

```bash
mkdir -p ~/qodex-lab && cd ~/qodex-lab
git clone https://github.com/QodeXcli/QodeX.git ~/qodex-src
cd ~/qodex-src
git checkout 498d4cd444449594c3fc80a6cd9d3b1c1e66094f
git apply /path/to/lab/patches/ollama-think-config.patch
npm install
npm run build
mkdir -p ~/.local/bin
ln -sf ~/qodex-src/bin/qodex.mjs ~/.local/bin/qodex
export PATH="$HOME/.local/bin:$PATH"
qodex --version
```

*Expected output:* `2.40.0`

---

## 2. Configure QodeX for Local Ollama `qwen3:8b` (Light Theme) (~10s)

```bash
mkdir -p ~/.qodex
cp /path/to/lab/qodex-config.yaml ~/.qodex/config.yaml
ollama list
```

*Verify:* `qwen3:8b` (`5.2 GB`) is listed, `providers.ollama.baseUrl` is `http://127.0.0.1:11434`, `ui.theme` is `light`, and `providers.ollama.think` is `false`.

---

## 3. Initialize Synthetic NetOps Workspace & Show Baseline Test Failure (~10s)

```bash
cd ~/qodex-lab
mkdir -p testdata auditor receipts
cp /path/to/testdata/*.cfg testdata/
cp /path/to/lab/auditor/*.py auditor/
git init -q
git config user.email "demo@lab.example"
git config user.name "Demo Operator"
git add testdata auditor
git commit -qm "Initial Cisco IOS auditor (6 of 7 rules)"

python3 -m unittest discover -s auditor -v
```

*Expected output:* `FAILED (failures=4)` — `no-snmpv2c-community` is not yet implemented, so `edge-rtr-01.cfg` and `branch-rtr-02.cfg` report 7 total findings instead of 9.

---

## 4. Set Local Audit Key & Pre-Warm Ollama KV Cache (~8s warm / ~85s cold)

```bash
export QODEX_AUDIT_KEY="demo-netops-audit-key-local-only"
qodex -m qwen3:8b -y --print "hi"
```

---

## 5. GREEN Run: Scoped Edit + Automated Verification + Signed Receipt (~6–14m on CPU)

```bash
qodex -m qwen3:8b -y \
  --scope auditor \
  --verify "python3 -m unittest discover -s auditor -v" \
  --rollback-on-fail \
  --receipt receipts/green.receipt.json \
  --print "Read auditor/audit.py. Replace the '# 7. no-snmpv2c-community (high) — TODO: implement check here' line in audit_config() using edit_text with code at 4-space indentation that checks: if any(line.startswith('snmp-server community ') for line in stripped): and appends Finding(rule_id='no-snmpv2c-community', severity='high', device=device, message='SNMPv2c community string configured'). Edit ONLY auditor/audit.py and stop."
```

Inspect the result:

```bash
echo "exit=$?"
git status --short
git diff
python3 -m unittest discover -s auditor -v
python3 auditor/audit.py testdata
```

*Expected:*
- QodeX exits `0`.
- Only `auditor/audit.py` changed (inside `--scope auditor`).
- `unittest` passes `6/6` tests (`OK`).
- `auditor/audit.py testdata` reports `0` findings on `core-sw-01.cfg`, `5` on `edge-rtr-01.cfg`, `4` on `branch-rtr-02.cfg` (`9` total).

Commit the verified change before demonstrating fail-closed rollback:

```bash
git add auditor
git commit -qm "Implement no-snmpv2c-community rule"
```

---

## 6. Fail-Closed Rollback Run: Breaking Edit Reverted Automatically (~6–12m on CPU)

```bash
qodex -m qwen3:8b -y \
  --scope auditor \
  --verify "python3 -m unittest discover -s auditor -v" \
  --rollback-on-fail \
  --receipt receipts/rollback.receipt.json \
  --print "Read auditor/audit.py. Using edit_text, remove the '# 3. ssh-v2 (high)' if-block from audit_config() in auditor/audit.py so it no longer checks 'ip ssh version 2'. Edit ONLY auditor/audit.py and stop."
```

Verify fail-closed behavior:

```bash
echo "exit=$?"
git status --short
git diff
python3 -m unittest discover -s auditor -v
```

*Expected:*
- QodeX exits non-zero (`1`).
- `git diff` is empty (transactional rollback restored `auditor/audit.py`).
- `unittest` still passes `6/6` tests (`OK`).

---

## 7. Offline Receipt Verification & 1-Byte Tamper Test (~5s)

```bash
qodex receipt verify --json receipts/green.receipt.json
echo "green_verify_exit=$?"

qodex receipt verify --json receipts/rollback.receipt.json
echo "rollback_verify_exit=$?"

cp receipts/green.receipt.json receipts/tampered.receipt.json
sed -i 's/"scope": "auditor"/"scope": "buditor"/' receipts/tampered.receipt.json
qodex receipt verify --json receipts/tampered.receipt.json
echo "tampered_verify_exit=$?"
```

*Expected:*
- `green.receipt.json`: exits `0` (valid hash chain + HMAC-SHA256 signature).
- `rollback.receipt.json`: exits `0` (valid hash chain + HMAC-SHA256 signature, verdict `ROLLED-BACK`).
- `tampered.receipt.json`: exits non-zero (HMAC signature mismatch detected offline).
