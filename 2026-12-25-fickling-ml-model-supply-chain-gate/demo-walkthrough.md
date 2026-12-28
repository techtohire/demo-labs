# Demo Walkthrough — Trail of Bits Fickling AI/ML Model Supply-Chain Security Gate

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 AI Defensive Security masterclass featuring `trailofbits/fickling`.
- Remind viewers at the opening to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Section 1: 3-Zone AI/ML Supply-Chain Architecture
- Show `gns3/topology.png` highlighting `ML-Train-Pipeline` (`10.87.10.10`), `Edge-FRR-FW`, `Model-Gate-Registry` (`172.16.87.10:8080`), and blocked `WAN-Attacker` (`10.87.30.10`).

## Section 2: Firewall & Zero-Execution Static Pickle Analysis
- Walk through `configs/edge-firewall.sh`, `configs/model_gate_server.py` (`Pickled.load` + `check_safety`, zero `pickle.loads()` execution!), and `configs/submit_models.py`.

## Section 3: Live 6/6 Verification & Wire Proof
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (WAN blocked + zero-exec health), T2 (HTTP 401 unauth), T3 (`LIKELY_OVERTLY_MALICIOUS` blocked 403), T4 (`LIKELY_SAFE` approved 200 + SHA-256), T5 (immutable ledger 0 WAN forgeries), and T6 (`eth1` wire PCAP).

## Outro CTA (Recording Cue — Closing)
- Summarize production AI defense: migrate to Safetensors where possible, gate legacy PyTorch/pickle models with Fickling + Cosign signatures, and isolate model registries behind default-drop firewalls.
- Remind viewers to explore Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
