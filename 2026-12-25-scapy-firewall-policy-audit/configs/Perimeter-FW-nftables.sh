#!/bin/sh
# Stateful Zone Firewall + Strict uRPF Anti-Spoofing Policy for Perimeter-FW (nftables)
# eth0 = WAN (198.51.100.1/24), eth1 = DMZ (172.16.30.1/24), eth2 = OSPF Transit (10.255.30.1/30)
set -e

# Enable strict reverse-path filtering in kernel as well
sysctl -w net.ipv4.conf.all.rp_filter=1 >/dev/null 2>&1 || true
sysctl -w net.ipv4.conf.eth0.rp_filter=1 >/dev/null 2>&1 || true

nft flush ruleset

nft -f - <<'EOF'
table inet perimeter_fw {
    chain prerouting_urpf {
        type filter hook prerouting priority raw; policy accept;
        # Strict uRPF (RFC 3704) on WAN ingress: drop packets whose source IP does not route back out eth0
        iifname "eth0" fib saddr . iif oif 0 counter drop
    }

    chain forward {
        type filter hook forward priority 0; policy drop;

        # Drop out-of-state / invalid TCP flags (XMAS FPU, NULL) and non-SYN new TCP sessions (unsolicited ACK bypass!)
        ct state invalid counter drop
        ct state new tcp flags & (fin|syn|rst|ack) != syn counter drop

        # Permit stateful return packets
        ct state established,related accept

        # Rule 10: Allow WAN -> DMZ HTTPS (443) and Web API (8080)
        iifname "eth0" oifname "eth1" ip saddr 198.51.100.0/24 ip daddr 172.16.30.10 tcp dport { 443, 8080 } counter accept

        # Rule 20: Allow WAN -> DMZ ICMP for reachability & TTL hop verification
        iifname "eth0" oifname "eth1" ip saddr 198.51.100.0/24 ip daddr 172.16.30.10 ip protocol icmp counter accept

        # Rule 30: Allow DMZ-App -> Corp-DB PostgreSQL (5432)
        iifname "eth1" oifname "eth2" ip saddr 172.16.30.10 ip daddr 10.30.40.10 tcp dport 5432 counter accept

        # Rule 40: Explicitly count & drop WAN -> DMZ admin ports (22, 8443)
        iifname "eth0" oifname "eth1" tcp dport { 22, 8443 } counter drop

        # Rule 50: Explicitly count & drop direct WAN -> Corp segmentation bypass
        iifname "eth0" oifname "eth2" ip daddr 10.30.40.0/24 counter drop
    }
}
EOF

echo "[OK] Perimeter-FW nftables stateful zone policy + strict uRPF applied"
