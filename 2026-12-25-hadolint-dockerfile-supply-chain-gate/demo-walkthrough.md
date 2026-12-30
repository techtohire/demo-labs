# Hadolint v2.17.0 Forced Dockerfile Supply-Chain Gate — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this live Hadolint v2.17.0 Dockerfile supply-chain security gate lab in GNS3, explore our comprehensive networking, automation, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career mentorship.

## Demo Walkthrough Steps
1. Present the 4-node, 3-zone forced build-gate topology (`Dev-Builder -> Edge-FRR-FW -> Hadolint-Gate -> Prod-Build-Registry`).
2. Prove `Edge-FRR-FW` blocks direct registry bypass from `Dev-Builder` (T1).
3. Submit a hardened pinned Alpine Dockerfile and verify HTTP 200 approval (T2).
4. Submit an unpinned `:latest` + `sudo` Dockerfile (`DL3007`, `DL3004`) and an unpinned `apt-get` + piped shell Dockerfile (`DL3008`, `DL4006`) — watch Hadolint block both with HTTP 403 (T3–T4).
5. Audit gateway stats, registry ledger, and WAN wire PCAP proving zero insecure Dockerfiles reached production (T5–T6).

## Closing CTA
Thanks for watching! Check out our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
