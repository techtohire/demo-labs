#!/usr/bin/env bash
# Step-by-step commands executed live on camera in 2027-01-01-fwconfigsanitizer-config-redaction-lab
set -euo pipefail

# Step 1: Pull live running configs from PAN-OS (XML API), Cisco ASAv (more system:running-config), and Cisco IOSv (show running-config)
#   pull-pan > configs/pan-fw01.xml
#   ssh-asa 'more system:running-config' > configs/asa-fw01.conf
#   ssh-ios 'show running-config' > configs/ios-rtr01.conf

# Step 2: Inspect plaintext secrets inside each pulled config
grep -n -E '<hostname>|<domain>|<phash>|<authpwd>|<privpwd>|<key>|<authentication-key>|<secret>|10\.180\.0\.11|203\.0\.113\.11' configs/pan-fw01.xml
grep -n -E 'hostname |domain-name |enable password|username |ospf message-digest|snmp-server user|snmp-server host|ntp authentication-key|pre-shared-key|key LabAsa' configs/asa-fw01.conf
grep -n -E 'hostname |ip domain|enable secret|username |key chain|key-string|ospf message-digest|ntp authentication-key|isakmp key|snmp-server community|password LabVty' configs/ios-rtr01.conf

# Step 3: Open scripts/fwconfigsanitizer.html OFFLINE in a local browser (file://...)
#   - Accept the best-effort risk disclaimer
#   - Upload configs/pan-fw01.xml, configs/asa-fw01.conf, and configs/ios-rtr01.conf one by one
#   - Click Sanitize, review warnings and Diff view, download sanitized configs + private .mapping.json files

# Step 4: Diff before vs after on CLI
diff -u  configs/pan-fw01.xml  configs/pan-fw01-sanitized.xml  | grep -E '^[+-][^+-]' | head -n 24
diff -u  configs/asa-fw01.conf configs/asa-fw01-sanitized.conf | grep -E '^[+-][^+-]' | head -n 24
diff -ub configs/ios-rtr01.conf configs/ios-rtr01-sanitized.conf | grep -E '^[+-][^+-]' | head -n 24

# Step 5: Run live secret-leak audit (exact CAUGHT vs MISSED counts) and offline CSP verification
python3 scripts/audit_leaks.py
grep -n 'Content-Security-Policy' scripts/fwconfigsanitizer.html
ls -lh configs/*.mapping.json
python3 scripts/verify.py
