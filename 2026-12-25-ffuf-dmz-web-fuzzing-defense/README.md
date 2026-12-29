# ffuf v2.3.0 DMZ Web Fuzzing, Header Cracking & nftables Rate-Limit Defense Lab

Watch the demo: https://www.youtube.com/watch?v=iDMgrRrbzgU

## Overview

Comprehensive hands-on Purple-Team security masterclass in GNS3 powered by ffuf v2.3.0 (ffuf/ffuf — 17,272+ stars on GitHub) and Linux kernel nftables! Watch 100% real, un-doctored GNS3 device consoles over a live GNS3 NAT internet uplink as we install ffuf and nftables from scratch, enumerate 5 leaked DMZ endpoints (/.env, /admin, /backup.sql, /metrics, /api/v1/debug), crack a weak X-API-Key debug token, flip DMZ-WebApp to hardened mode, activate kernel nftables fuzz_guard rate limiting on Edge-FW, and prove 0 leaks remain with live kernel drop counters and wire PCAP!

Upstream open-source project: ffuf on GitHub: https://github.com/ffuf/ffuf

## Contents

- scripts/ — build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — dmz_webapp.py, edge-frr.conf, nftables-fuzz-guard.conf, wordlist-keys.txt, wordlist-paths.txt
- gns3/ — ffuf-dmz-web-fuzzing-defense.gns3, ffuf-dmz-web-fuzzing-defense.gns3project, topology.json, topology.png, topology.svg
- demo-walkthrough.md
- ffuf-dmz-web-fuzzing-defense-chapters.txt
- ffuf-dmz-web-fuzzing-defense-youtube-description.txt

These files accompany the video on the Network Technician channel.
