#!/usr/bin/env bash
# Replicate the 4-node GNS3 topology for 2027-01-01-fwconfigsanitizer-config-redaction-lab
# Nodes wired into Mgmt-Switch (10.180.0.0/24):
#   PAN-FW01  (palo_alto_vm_12.2.4, -cpu host) -> 10.180.0.11/24
#   ASA-FW01  (Cisco ASAv 9.24.1 CML)          -> 10.180.0.12/24
#   IOS-RTR01 (Cisco IOSv 15.9.3-M12 CML)      -> 10.180.0.13/24
#   Sanitizer-Host (Linux host)                -> 10.180.0.10/24
set -euo pipefail

echo "1. Import gns3/fwconfigsanitizer-config-redaction-lab.gns3project in GNS3 (or build the 4 nodes above)."
echo "2. Download upstream mechubsec/fwconfigsanitizer v0.3.0 index.html (included at scripts/fwconfigsanitizer.html)."
echo "3. Ensure all credentials configured on PAN-FW01, ASA-FW01, and IOS-RTR01 are THROWAWAY LAB-ONLY secrets."
echo "4. Run scripts/run_demo_steps.sh from Sanitizer-Host to pull configs, sanitize offline, diff, and audit leaks."
