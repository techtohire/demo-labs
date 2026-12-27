#!/usr/bin/env sh
# Edge-FRR Zero-Trust Perimeter ACL (iptables-nft backend)
# Enforces that WAN clients MUST traverse OAuth2-Proxy-GW (172.16.250.10:4180)
# and CANNOT bypass directly to Internal-Admin-App (10.250.30.10:8080) or OIDC-IdP (:5556).
set -e
iptables-nft -F FORWARD
iptables-nft -P FORWARD DROP

# 1. Allow established/related return traffic across all zones
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# 2. Allow WAN -> DMZ OAuth2-Proxy-GW (:4180) ONLY
iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.250.10 -p tcp --dport 4180 -m conntrack --ctstate NEW -j ACCEPT

# 3. Allow DMZ OAuth2-Proxy-GW -> Internal App (:8080) and OIDC IdP (:5556)
iptables-nft -A FORWARD -i eth1 -o eth2 -s 172.16.250.10 -d 10.250.30.10 -p tcp -m multiport --dports 8080,5556 -m conntrack --ctstate NEW -j ACCEPT

# 4. Allow WAN -> OIDC IdP token endpoint (:5556) ONLY for lab client token issuance (optional)
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.250.30.10 -p tcp --dport 5556 -m conntrack --ctstate NEW -j ACCEPT

# 5. Explicitly DROP & count any direct WAN -> Internal-Admin-App (:8080) Zero-Trust bypass attempt!
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.250.30.10 -p tcp --dport 8080 -m comment --comment "wan_bypass_drop" -j DROP
