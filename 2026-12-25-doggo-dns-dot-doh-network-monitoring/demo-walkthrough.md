# mr-karan/doggo v1.5.0 Multi-Protocol DNS & DoH Monitoring — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this live doggo v1.5.0 UDP, TCP, and DNS-over-HTTPS monitoring lab in GNS3, explore our comprehensive networking, automation, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career mentorship.

## Demo Walkthrough Steps
1. Explain the 4-node segmented DNS/DoH topology (`NetMon-Doggo-Probe -> Edge-FRR-FW -> Core-DNS-Server`, plus blocked `WAN-Spoofer`).
2. Prove `Edge-FRR-FW` blocks `WAN-Spoofer` UDP/53 and DoH :8443 queries (T1).
3. Run `doggo --json` over UDP/53 and TCP/53 to validate `A` and `TXT` DMARC records (T2).
4. Query RFC 8484 encrypted DNS-over-HTTPS via `doggo --skip-hostname-verification @https://172.16.97.10:8443/dns-query --json` (T3).
5. Verify `NXDOMAIN` handling, inject live DNS record drift (`198.51.100.99`), catch it immediately, and verify clean remediation (T4–T5).
6. Inspect `captures/doggo-dns-doh.pcap` proving live UDP/53, TCP/53, and TLS DoH/8443 traffic with zero WAN leakage (T6).

## Closing CTA
Thanks for watching! Check out all our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
