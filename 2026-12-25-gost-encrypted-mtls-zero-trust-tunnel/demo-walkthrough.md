# Demo Walkthrough — go-gost v3.3.3 Encrypted mTLS Zero-Trust Tunnel Lab

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we deploy go-gost v3.3.3 across a live three-zone routed GNS3 network to enforce mutual-TLS encrypted relaying over an untrusted WAN, block direct plaintext bypasses, reject rogue client certificates fail-closed, and prove zero plaintext secret leakage by scanning every raw byte of our live wire PCAP, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to launch `Branch-Client`, `Untrusted-WAN`, `HQ-GOST-GW`, and `Private-App`, generate a private Root CA and mTLS certificates, and disable `OOB-NAT`.
2. **Negative Security Tests:** Verify direct `Branch-Client -> Private-App:9000` is BLOCKED by `Untrusted-WAN` and missing/rogue client certs are REJECTED by `HQ-GOST-GW:8443`.
3. **Encrypted Tunnel & Wire Proof:** Run `python3 scripts/verify.py` to deliver 5/5 verified secret payloads through `127.0.0.1:8080`, inspect `captures/gost-mtls-wan-wire.pcap` proving `plaintext_secret_leaks=0`, and verify `captures/private-app-access.jsonl`!

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 go-gost v3.3.3 mTLS Zero-Trust tunnel masterclass! Be sure to explore all of our networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more engineering guides and career resources.
