# Sanitize Firewall & Router Configs Before Sharing — fwconfigsanitizer on PAN-OS, ASA, IOS

Watch the demo: https://www.youtube.com/watch?v=SWTwHEQcWno

## Overview

Every config you paste into a ticket, a forum post, a vendor case or an AI tool carries your network in plain text: local user password hashes, SNMPv3 auth and privacy keys, routing-protocol key chains, NTP keys, pre-shared keys, management IPs and hostnames. This demo builds the habit that fixes it.

In a live GNS3 lab, the running configs are pulled on camera from three platforms — a Palo Alto PAN-OS firewall, a Cisco ASAv and a Cisco IOSv router — and the secrets in each one are shown where they sit. Each config then goes through fwconfigsanitizer, a single offline HTML file that redacts IPs, passwords, hostnames and keys while keeping the config's structure and syntax intact, so the cleaned file is still worth reading. The before and after are diffed on screen, and the sanitized files are searched for the real addresses and keys to prove nothing leaked. The demo also tests the secret types engineers forget — the SNMPv3 privacy key and the OSPF key chain among them — against the tool's latest redaction fixes, and reports what it catches and what it misses, live.

Nothing in this demo is pre-captured: every config is pulled, sanitized and checked on camera, exactly as it happens.

## Contents

- `scripts/audit_leaks.py`
- `scripts/fwconfigsanitizer.html`
- `scripts/run_demo_steps.sh`
- `scripts/setup_lab.sh`
- `scripts/verify.py`
- `configs/asa-fw01-sanitized.conf`
- `configs/asa-fw01.conf`
- `configs/asa-fw01.mapping.json`
- `configs/ios-rtr01-sanitized.conf`
- `configs/ios-rtr01.conf`
- `configs/ios-rtr01.mapping.json`
- `configs/pan-fw01-sanitized.xml`
- `configs/pan-fw01.mapping.json`
- `configs/pan-fw01.xml`
- `gns3/lab_state.json`
- `gns3/topology.json`
- `fwconfigsanitizer-config-redaction-lab-chapters.txt`
- `fwconfigsanitizer-config-redaction-lab-youtube-description.txt`

Note: `gns3/fwconfigsanitizer-config-redaction-lab.gns3project` (622 MB, containing VM disk images) exceeds GitHub's file size limits and was not pushed.

These files accompany the video on the Network Technician channel.
