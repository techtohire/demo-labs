# Kyverno v1.20.0 Forced Policy-as-Code Admission Gate — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this live Kyverno v1.20.0 Policy-as-Code admission gate lab in GNS3, explore our comprehensive networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career mentorship.

## Demo Walkthrough Steps
1. Present the 4-node, 3-zone forced Policy-as-Code topology (`GitOps-Client -> Edge-FRR-FW -> Kyverno-Policy-Gate -> Prod-Cluster-API`).
2. Prove `Edge-FRR-FW` blocks direct cluster bypass from `GitOps-Client` (T1).
3. Submit a compliant non-privileged pinned Pod manifest and verify HTTP 200 approval (T2).
4. Submit manifests violating `deny-privileged-containers` + `require-pinned-image-tag` and `deny-host-network` — watch Kyverno block both with HTTP 403 (T3–T4).
5. Audit gateway stats, applied ledger, and WAN wire PCAP proving zero non-compliant manifests reached production (T5–T6).

## Closing CTA
Thanks for watching! Check out all our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
