#!/bin/sh
# Stateful Zone Firewall Policy for IDS-FW using nftables
# eth0 = WAN transit (Edge-R1), eth1 = Corp transit (Core-R2), eth2 = DMZ, eth3 = OOB-NAT
set -e

MODE="${1:-ids}"

nft flush ruleset

if [ "$MODE" = "ips" ]; then
    IPS_RULES='
        iifname "eth0" oifname "eth2" ip saddr 198.51.100.0/24 ip daddr 172.16.10.10 tcp dport 8080 queue num 0 bypass
        iifname "eth2" oifname "eth0" ip saddr 172.16.10.10 ip daddr 198.51.100.0/24 tcp sport 8080 queue num 0 bypass
    '
else
    IPS_RULES=''
fi

nft -f - <<EOF
table inet zone_fw {
    chain forward {
        type filter hook forward priority 0; policy drop;

        # Optional inline Suricata NFQUEUE IPS hook on WAN <-> DMZ HTTP traffic (evaluated BEFORE established accept!)
        ${IPS_RULES}

        # Stateful return traffic
        ct state established,related accept

        # Zone Policy 1: Allow WAN -> DMZ Web API (TCP/8080) & ICMP health checks
        iifname "eth0" oifname "eth2" ip saddr 198.51.100.0/24 ip daddr 172.16.10.10 tcp dport 8080 accept
        iifname "eth0" oifname "eth2" ip saddr 198.51.100.0/24 ip daddr 172.16.10.10 ip protocol icmp accept

        # Zone Policy 2: Allow DMZ -> Corp Internal API (TCP/8000) & ICMP
        iifname "eth2" oifname "eth1" ip saddr 172.16.10.0/24 ip daddr 10.10.20.10 tcp dport 8000 accept
        iifname "eth2" oifname "eth1" ip saddr 172.16.10.0/24 ip daddr 10.10.20.10 ip protocol icmp accept

        # Zone Policy 3: Allow Corp -> DMZ admin/monitoring
        iifname "eth1" oifname "eth2" ip saddr 10.10.20.0/24 ip daddr 172.16.10.0/24 accept

        # Zone Policy 4: Explicitly count & drop direct WAN -> Corp bypass attempts
        iifname "eth0" oifname "eth1" ip saddr 198.51.100.0/24 ip daddr 10.10.20.0/24 counter drop
    }
}
EOF

echo "[OK] IDS-FW nftables zone policy applied (mode=$MODE)"
