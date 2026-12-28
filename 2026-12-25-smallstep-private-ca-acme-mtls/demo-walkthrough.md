# Recording-Ready Demo Walkthrough: Smallstep step-ca v0.31.0 Private PKI, ACME & mTLS

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and `https://github.com/smallstep/certificates` (`9,187★`).
- **Narration cue:**
  > Welcome! Before we build this automated Private Enterprise PKI & mTLS lab in GNS3 with Smallstep step-ca v0.31.0, be sure to check out our complete networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides.
  > Today we are deploying an air-gapped Root + Intermediate CA with RFC 8555 ACME enabled, enrolling 24-hour short-lived TLS 1.3 mTLS certificates across routed zones, blocking missing and rogue client certs, and proving live automated X.509 serial rotation via `step ca renew`!

## Live Verification (`python3 scripts/verify.py`)
1. `step-ca v0.31.0` healthy + RFC 8555 ACME directory live + OOB-NAT `DOWN`.
2. Strict mTLS rejects both missing client cert AND rogue self-signed client cert.
3. Valid Smallstep 24h client cert (`client.corp.example`) achieves TLS 1.3 mTLS `200 OK` across `Edge-FRR`.
4. Live `step ca renew --force` rotates DMZ server X.509 serial cleanly with zero trust disruption + wire PCAP saved to `captures/smallstep-pki-renewal.pcap`.

## Outro & Viewer Resources
- **Narration cue:**
  > Six out of six live PKI and mTLS checks passed end-to-end in GNS3! Check out all of our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs. Thanks for watching!
