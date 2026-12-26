#!/bin/sh
# WAF-GW Anti-Bypass nftables Firewall Policy
# Forces ALL untrusted WAN traffic to terminate at Coraza WAF (172.16.90.1:80).
# Explicitly DROPS any direct WAN -> App-Backend (172.16.90.10:8080) bypass attempt!
set -e

nft flush ruleset

nft -f - <<'EOF'
table inet waf_perimeter {
    chain forward {
        type filter hook forward priority 0; policy drop;
        ct state established,related accept
        # Explicit counter drop for direct WAN -> DMZ App-Backend WAF bypass attempts
        iifname "eth0" oifname "eth1" ip saddr 203.0.113.0/24 ip daddr 172.16.90.0/24 counter drop
    }
}
EOF
