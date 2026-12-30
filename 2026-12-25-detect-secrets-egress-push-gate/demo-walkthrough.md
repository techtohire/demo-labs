# Yelp detect-secrets 1.5.0 Forced Push Gate — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this hands-on Yelp detect-secrets 1.5.0 network push gate lab in GNS3, explore our comprehensive networking, automation, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and mentorship.

## Demo Walkthrough Steps
1. Explain the 4-node, 3-zone forced DevSecOps push-gate topology (`Dev-Workstation -> Edge-FRR-FW -> SecretGate-Proxy -> Prod-Git-Registry`).
2. Prove `Edge-FRR-FW` blocks direct push bypasses from `Dev-Workstation` to `Prod-Git-Registry` (T1).
3. Push a clean FRR BGP configuration and verify HTTP 200 acceptance (T2).
4. Push configs containing a simulated AWS Access Key and an RSA private key header — watch `Yelp/detect-secrets` block both with HTTP `403 SECRET_DETECTED` (T3–T4).
5. Audit gateway stats, production Git commits, and the WAN wire PCAP proving zero leaked secret bytes ever crossed the wire (T5–T6).

## Closing CTA
Thanks for watching! Check out all our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
