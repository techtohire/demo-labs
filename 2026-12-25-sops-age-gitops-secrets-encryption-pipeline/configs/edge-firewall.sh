#!/bin/sh
# Edge-FRR-FW Separation-of-Duties Policy for SOPS + Age GitOps Secrets Lab (Demo #71)
# eth0: Dev-Workstation   (10.73.10.0/24 - Public Age Key ONLY)
# eth1: GitOps-Hub        (172.16.73.0/24 - Encrypted Artifact Store :8080)
# eth2: Prod-Deployer     (10.73.30.0/24 - Private Age Key Holder)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter enforcing separation of duties: Dev-Workstation CANNOT reach Prod-Deployer!
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.73.30.10 -j DROP

# Allow Dev-Workstation (push) & Prod-Deployer (pull) ONLY to GitOps-Artifact-Hub (:8080)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.73.10.10 -d 172.16.73.10 -p tcp --dport 8080 -j ACCEPT
iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.73.30.10 -d 172.16.73.10 -p tcp --dport 8080 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -p icmp -j ACCEPT
iptables-nft -A FORWARD -i eth2 -o eth1 -p icmp -j ACCEPT
