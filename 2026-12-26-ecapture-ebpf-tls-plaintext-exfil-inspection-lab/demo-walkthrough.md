# Recording Walkthrough — gojue/ecapture v2.12.2 Zero-CA eBPF TLS Plaintext Inspection & Containment

## Intro CTA
Welcome to Network Technician! In this hands-on GNS3 Network Security lab, we deploy **gojue/ecapture v2.12.2** (**15,681+ stars**), an eBPF uprobe TLS inspection tool that captures encrypted HTTPS plaintext straight out of OpenSSL 3.0 memory with **zero MITM proxy and zero custom CA**, catches covert data exfiltration invisible on a wire PCAP, and triggers surgical `iptables-nft` firewall containment. Before we begin, check out our full networking, cloud, and cybersecurity courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Demo Flow
1. **Architecture Walkthrough (`gns3/topology.png`):** Explain how `App-Client-eCapture` runs eBPF uprobes on `libssl.so.3` while communicating over end-to-end TLS through `Edge-Firewall-FRR` to `Trusted-TLS-API` (`:443`) and `Rogue-TLS-C2` (`:443`).
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `ECAPTURE_BIN=/path/to/ecapture python3 scripts/setup_lab.py`.
3. **Live Verification (`python3 scripts/verify.py`):**
   - **Check 1:** Attach `ecapture tls --model text --text-source hook` to Ubuntu 24.04 `libssl.so.3`.
   - **Check 2:** Send live HTTPS requests to `Trusted-TLS-API` and an encrypted `POST /exfil` carrying `EXFIL_TOKEN_9842_CUSTOMER_LEDGER` to `Rogue-TLS-C2`.
   - **Check 3:** Show `captures/ecapture-decrypted-tls.log` revealing the exact HTTP headers and JSON body in plaintext without any MITM proxy!
   - **Check 4:** Trigger authenticated `Edge-Firewall-FRR` Containment API (`401` without `X-API-Key` -> `200` with token).
   - **Check 5:** Prove surgical isolation: `Rogue-TLS-C2` is 100% DROPPED while `Trusted-TLS-API` continues returning `200 OK`.
   - **Check 6:** Prove via `captures/ecapture-tls-wire.pcap` that `secret_visible_on_wire=False` (encryption 100% intact on the wire, zero WAN leakage!).

## Outro CTA
Thanks for watching Network Technician! Download the portable GNS3 project and automation scripts from the demo folder, and check out our Udemy courses at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.
