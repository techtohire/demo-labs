# Demo Walkthrough — mkcert Internal PKI & Multi-SAN TLS Verification Lab

> **Viewer Note (Intro CTA):** Before we mint a multi-SAN internal TLS certificate with mkcert and test strict X.509 validation across our firewalled lab, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Clean Internal PKI Separation With `mkcert`
- **Highlight on screen:** `gns3/topology.png` and `configs/nginx-tls.conf`.
- **Narration cue:** Emphasize the golden rule of internal PKI: `rootCA-key.pem` NEVER leaves `PKI-Admin`. Servers receive ONLY their signed leaf cert+key, and clients receive ONLY the public `rootCA.pem`.

## Segment 2: 3-Zone Air-Gapped Lab Deployment
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```

## Segment 3: Live 6-Check Verification
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. `PKI-Admin` isolated behind `Edge-FRR-FW` & zero `rootCA-key.pem` leak.
  2. `openssl x509` verifies all 3 SANs (`api.corp.lab`, `portal.corp.lab`, `172.16.60.10`).
  3. Untrusted baseline fails strict TLS (`curl exit 60`).
  4. Trusted `--cacert rootCA.pem` passes all 3 SANs (`HTTP 200 OK`).
  5. Hostname mismatch (`rogue.evil.lab`) still fails strict SAN check (`curl exit 60`).
  6. Wire PCAP (`captures/mkcert-tls.pcap`) captures live TLS 1.3 handshakes on TCP `443`.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live mkcert internal PKI lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
