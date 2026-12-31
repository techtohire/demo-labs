# Recording Walkthrough — cloudflare/gortr v0.15.0 RPKI-to-Router & FRR BGP Hijack Defense Lab

## Intro CTA
Welcome! Before we deploy live RPKI Route Origin Validation with Cloudflare's GoRTR and FRRouting in GNS3, check out our networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step 1: RPKI-to-Router Architecture & Hijack Scenarios
- Show `gns3/topology.png` and explain how `GoRTR-RPKI-Cache` speaks RFC 8210 RTR directly to FRR's `bgpd -M rpki` module.
- Explain why `maxLength: 24` defeats BOTH origin-AS hijacks AND more-specific `/25` sub-prefix hijacks that normally win longest-prefix match!

## Step 2: Live Verification & Dynamic ROA Update
- Run `python3 scripts/build_gns3_lab.py`, `python3 scripts/setup_lab.py`, and `python3 scripts/verify.py`.
- Highlight all 6 verified checks:
  - T1 & T2: GoRTR isolated from external peers, Prometheus `/metrics` live, and FRR `show rpki prefix-table` synced with `198.51.100.0/24 -> AS65602`.
  - T3 & T4: Both AS 65666 origin hijack AND `/25` sub-prefix hijack dropped cleanly while `Corp-Client` reaches `198.51.100.1` strictly via `Legit-Peer-AS65602`.
  - T5 & T6: Publishing `rpki-v2.json` triggers a live GoRTR RTR Serial Notify that evicts AS 65666 from `203.0.113.0/24` and promotes AS 65602 to `LP 200`, captured on `captures/gortr-rpki-rtr.pcap`.

## Outro CTA
Thanks for watching! Explore all of our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
