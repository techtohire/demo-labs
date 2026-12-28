# Demo Walkthrough: SOPS v3.13.3 + Age v1.4.0 Zero-Cleartext GitOps Secrets Pipeline

## Intro & Course Resources
Welcome to this hands-on GNS3 DevSecOps and open-source security walkthrough! Before we build an air-gapped separation-of-duties secrets pipeline with SOPS and Age, check out our structured Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & Separation of Duties
- Walk through `gns3/topology.png`: `Dev-Workstation` (public Age key only), `Edge-FRR-FW` (drops `Dev -> Prod` directly), `GitOps-Artifact-Hub` (zero-knowledge ciphertext store `:8080`), and `Prod-Deployer` (isolated private Age key).
- Highlight `--encrypted-regex` keeping `env` and `router_asn` readable while wrapping every secret in `ENC[AES256_GCM,...]`.

## 2. Live Provisioning & 6-Test Cryptographic Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
- Show all 6 passing tests: `Dev -> Prod` blocked at `Edge-FRR-FW`, Dev encrypts cleanly yet cannot decrypt, Hub holds ciphertext only, Prod decrypts all 3 secrets, tampering `router_asn` fails SOPS MAC verification, and the `:8080` wire PCAP proves zero cleartext secrets on the network.

## Outro & Next Steps
You now have a complete, repeatable GNS3 reference pipeline for GitOps secrets encryption using SOPS and Age. Check out our full Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
