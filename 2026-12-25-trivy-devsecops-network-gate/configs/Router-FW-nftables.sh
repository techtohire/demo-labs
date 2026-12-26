#!/bin/sh
# Stateful DevSecOps Zone Firewall on Router-FW (nftables)
# eth0 = Dev-LAN (10.70.10.0/24), eth1 = CI-SecOps (10.70.20.0/24), eth2 = Prod-Deploy (10.70.30.0/24)
set -e

nft flush ruleset

nft -f - <<'EOF'
table inet devsecops_fw {
    chain forward {
        type filter hook forward priority 0; policy drop;

        ct state established,related accept

        # Rule 10: Allow Dev-Workstation -> Git-Artifact-Srv (TCP/8080) to upload release bundles
        iifname "eth0" oifname "eth1" ip saddr 10.70.10.10 ip daddr 10.70.20.10 tcp dport 8080 counter accept

        # Rule 20: Allow ONLY Trivy-Gate (10.70.20.20) -> Prod-Server (10.70.30.10:9000) for verified promotions
        iifname "eth1" oifname "eth2" ip saddr 10.70.20.20 ip daddr 10.70.30.10 tcp dport 9000 counter accept

        # Rule 30: Explicitly block & count direct Dev -> Prod bypass attempts
        iifname "eth0" oifname "eth2" ip saddr 10.70.10.0/24 ip daddr 10.70.30.0/24 counter drop
    }
}
EOF

echo "[OK] Router-FW DevSecOps nftables zone segmentation policy applied"
