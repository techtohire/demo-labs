# Demo Walkthrough — Ghostunnel v1.12.0 Zero-Trust mTLS Proxy in GNS3

## Intro & Viewer Reminder
Welcome! Before we wrap a legacy plaintext API in zero-trust mutual TLS using **Ghostunnel v1.12.0** inside GNS3, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Walkthrough Segments
1. **Why Hairpin mTLS for Legacy Services:** Show `Edge-FRR-FW` dropping direct `.10.10 -> .20.10:8080` plaintext bypass and `WAN-Attacker` probes cold.
2. **X.509 Client Identity Enforcement (`--allow-cn`):** Test no-cert TLS (rejected), CA-signed `CN=rogue-intern.corp.lab` (rejected), and `CN=payments-svc.corp.lab` (HTTP 200 Treasury payload).
3. **Ghostunnel Health & Encrypted Wire Proof:** Query `/_status` (`ok=true, backend_ok=true`) and verify `captures/ghostunnel-mtls-wire.pcap` has zero cleartext tokens on the Client LAN wire.

## Outro & Viewer Reminder
Thanks for watching! Explore all our networking, TLS/PKI, and security courses on Udemy at https://www.udemy.com/user/ccai/ and connect with us at https://www.techtohire.com/about.
