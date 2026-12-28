# Demo Walkthrough — OPA Conftest v0.71.1 Rego Network Policy Audit Gate Lab

## Opening & Viewer CTA
- Welcome viewers to this hands-on Open-Source Security Tools GNS3 masterclass featuring **OPA Conftest `v0.71.1`** (`https://github.com/open-policy-agent/conftest`, 3,326★).
- Remind viewers to explore comprehensive hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.

## Step 1 — Rego v1 Policy-as-Code Rules (`configs/policy/network_security.rego`)
- Inspect all 4 `deny contains msg if` rules blocking Telnet, SSH password auth, `0.0.0.0/0` management CIDRs, and disabled BGP GTSM TTL-security.

## Step 2 — Phase 1 Catch (4 Failures) → Phase 2 Remediation (0 Failures) & PCAP Proof
- Run `python3 scripts/verify.py` and compare `captures/conftest-phase1-fail.json` vs `captures/conftest-phase2-pass.json` plus `captures/conftest-config-audit.pcap`.

## Closing & Viewer CTA
- Highlight Option A (portable `.gns3project` import) and Option B (`scripts/build_gns3_lab.py` + `setup_lab.py` + `verify.py`).
- Remind viewers once more to check out hands-on courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
