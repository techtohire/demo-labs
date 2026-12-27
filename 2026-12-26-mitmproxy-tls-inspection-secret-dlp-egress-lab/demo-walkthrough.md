# Recording Walkthrough — mitmproxy/mitmproxy v12.3.2 Enterprise TLS Inspection & Secret-Exfiltration DLP Lab

## Intro & Viewer Reminder
- Welcome viewers to this hands-on GNS3 Network Security lab demonstrating **Mitmproxy v12.3.2** as an enterprise TLS-inspecting Data Loss Prevention (DLP) egress gateway.
- Remind viewers to check out our networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Chapter 1: Mandatory Hairpin TLS Architecture
- Walk through `gns3/topology.png`: show how `Edge-Firewall` drops direct workstation-to-SaaS HTTPS traffic and forces every outbound TLS session through `Mitmproxy-TLS-Gateway`.
- Explain dual-leg certificate verification: `Corp-Workstation` validates the enterprise Mitmproxy CA, while `Mitmproxy-TLS-Gateway` validates `External-SaaS-API` against `saas-ca.pem`.

## Chapter 2: Launching the Lab & Verifying Bypass Blocking
- Run `scripts/build_gns3_lab.py` and `scripts/setup_lab.py`.
- Show that direct TCP `:443` connections time out at `Edge-Firewall` and that clients lacking the enterprise CA fail with `CERTIFICATE_VERIFY_FAILED`.

## Chapter 3: Deep HTTPS Payload Inspection with `dlp_guard.py`
- Show a clean HTTPS upload passing through `mitmdump`, receiving `X-DLP-Inspected: mitmproxy-12.3.2`, and reaching `External-SaaS-API`.
- Send encrypted AWS access key (`AKIA...`) and production Bearer token (`sk-prod-...`) payloads and highlight immediate `HTTP 403 Forbidden` blocks inside the TLS tunnel.

## Chapter 4: Authenticated Dynamic Policy Reload & Wire PCAP Proof
- Demonstrate `401 Unauthorized` vs `200 OK` on the DLP Policy API (`:9090`), hot-adding a custom project codename rule without restarting `mitmdump`.
- Inspect `captures/verify-output.txt` (`6/6 CHECKS PASSED`), `captures/mitmproxy-dlp-sample.jsonl`, and `captures/mitmproxy-external-egress.pcap` proving zero secret leakage and zero bypass packets.

## Outro & Viewer Reminder
- Summarize key engineering takeaways and remind viewers to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
