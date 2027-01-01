# Demo Walkthrough: BIND 9.18 DNSSEC Cryptographic Validation (AD vs Tampered SERVFAIL vs +cd) + Concise RPZ & MikroTik CHR 7.25.1

## Opening Reminder
Welcome! Before we dive into DNSSEC cryptographic validation, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/, and remember that at https://techtohire.com (https://www.techtohire.com/about) we offer consulting services — please send a request if you need help and we will get back to you as soon as possible.

## Scene-by-Scene Flow
- **Scene 0 (Intro & Contrast):** Headlines on cryptographic DNSSEC validation (the new material), explicitly noting that RPZ is compressed into a brief second act building on our earlier Unbound RPZ demo.
- **Scene 1 (Core Concepts Flowchart):** ECDSA P-256 `DNSKEY`/`DS`/`RRSIG` Trust Anchor, `AD` vs `CD` Flags, Why Forged Signatures Trigger `SERVFAIL`, `delv +rtrace` Chain Tracing, and Concise RPZ + MikroTik `:53` Egress Lock.
- **Scene 2–3 (Architecture & 1-Hop Packet Walks):** Walk 1 contrasts valid `bank.corp.test` (`AD`) vs forged `tampered.corp.test` (`SERVFAIL`) vs `+cd` diagnostic proof; Walk 2 shows concise RPZ `NXDOMAIN` + MikroTik CHR dropping direct `:53` bypass.
- **Scene 4 (Config Walkthrough):** `configs/named.conf.options` (`dnssec-validation yes`, `trust-anchors`, `min-update-interval 1;`), `configs/db.rpz.local`, and `configs/mikrotik-edge-gw.rsc`.
- **Scene 5 (`s04_00` & `s04_01`):** MikroTik CHR 7.25.1 & BIND 9.18.49 identity, followed by unprotected baseline accepting forged `198.51.100.99` and reaching `C2_BEACON_ACTIVE`.
- **Scene 6 (`s05_00`..`s05_02`):** Live DNSSEC enablement -> `bank.corp.test` returns `NOERROR + AD + RRSIG` -> `tampered.corp.test` returns `SERVFAIL` while `+cd` returns `198.51.100.99` (`dnssec.log`: `no valid signature found`) -> concise RPZ `NXDOMAIN` + MikroTik CHR `+3` bypass drops.
- **Scene 7 (`s06_00` & `s06_01`):** `delv +rtrace` valid vs tampered + `rndc status`, followed by surgical RPZ rollback (`2026123102`) and clean restore (`2026123103`) explaining BIND9's SOA serial & `min-update-interval` discipline!
- **Scene 8 (`s07_00` & `s07_01`):** Synced Light-Theme BIND9 DNSSEC & RPZ Audit Portal.
- **Scene 9–10 (5-Question Quiz & Closing CTAs):** 5 multiple-choice questions + final Udemy (https://www.udemy.com/user/ccai/) and TechToHire consulting (https://techtohire.com / https://www.techtohire.com/about) reminders.
