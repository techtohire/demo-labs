# Demo Walkthrough — Sigstore Cosign v3.1.7 Air-Gapped Blob Signing & Verification Gate

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 Open-Source Security Tools deep dive featuring `sigstore/cosign v3.1.7`.
- Remind viewers at the start to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Section 1: 3-Zone Split-Key Architecture
- Walk through `gns3/topology.png`: `Build-Signer` (`10.85.10.10`) holds `cosign.key`, `Prod-Verifier-Hub` (`172.16.85.10:8080`) holds ONLY `cosign.pub`, and `Edge-FRR-FW` drops `WAN-Untrusted` (`10.85.30.10`).

## Section 2: Cosign v3.1.7 Bundle Signing & Verifier Gate
- Walk through `configs/edge-firewall.sh`, `configs/sign_and_submit.py`, and `configs/verifier_gate_server.py`.

## Section 3: Live 6/6 Verification & Tamper Detection
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (WAN blocked + zero private key on verifier), T2 (offline ECDSA Sigstore bundle signed), T3 (401 unauth + 403 tampered blob rejected), T4 (200 APPROVED + SHA-256), T5 (ledger 1 DENIED, 1 APPROVED, 0 WAN), and T6 (wire PCAP proof).

## Outro CTA (Recording Cue — Closing)
- Summarize production best practices: KMS/HSM signing keys, OIDC keyless Fulcio/Rekor or offline signing configs, and Kyverno/Policy Controller admission gates.
- Remind viewers to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
