# OPNsense + ZedmOS NGFW Deep Dive — Practice Lab & Verification Scripts

Reproducible lab launcher, live LAN client verification suite, and offline policy auditor for deploying **ZedmOS** inline on **OPNsense 26.x** to inspect and control real internet traffic across **Applications**, **URL Categories**, and **AI-Based Services (Shadow AI Governance)**.

## Files Included
- `launch-opnsense-lab.sh`: Ephemeral QEMU/KVM launcher (`-enable-kvm -cpu host -smp 4 -m 8192`) using a temporary copy-on-write disk overlay that auto-cleans on exit.
- `verify-zedmos-policies.sh`: Run from a LAN test client behind OPNsense to verify real internet traffic against Baseline Allow, Application Control, URL Filtering, and AI Traffic Control (ChatGPT, OpenAI API, Claude, Gemini, Perplexity).
- `zedmos_policy_audit.py`: Offline 5-case NGFW policy simulator and guardrail auditor (`--self-test`).

## Quick Start
```bash
# 1. Run offline 5/5 policy guardrail self-test
python3 scripts/zedmos_policy_audit.py --self-test

# 2. Syntax-check shell helpers
bash -n scripts/launch-opnsense-lab.sh && bash -n scripts/verify-zedmos-policies.sh

# 3. Launch ephemeral OPNsense VM (set OPNSENSE_BASE_IMG to your local .img)
OPNSENSE_BASE_IMG=/path/to/OPNsense-26.1.6-serial-amd64.img bash scripts/launch-opnsense-lab.sh

# 4. Inside OPNsense Shell (option 8), install ZedmOS via the 1-line command from:
#    https://www.zedmos.com/en/download
#    (Free Home Edition covers up to 10 devices with no credit card required.)

# 5. From a LAN client behind OPNsense, run live internet verification:
bash scripts/verify-zedmos-policies.sh
```
