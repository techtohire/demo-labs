#!/usr/bin/env bash
set -euo pipefail

AUTH_IP="172.28.0.20"

log() {
    printf '[authenticator] %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

log "Waiting for eth0 to have IP ${AUTH_IP}..."
for _ in $(seq 1 30); do
    if ip -4 addr show dev eth0 | grep -q "${AUTH_IP}/"; then
        break
    fi
    sleep 0.5
done

if ! ip -4 addr show dev eth0 | grep -q "${AUTH_IP}/"; then
    log "ERROR: eth0 did not receive ${AUTH_IP}"
    ip -4 addr show dev eth0 || true
    exit 1
fi

mkdir -p /var/lib/misc /var/run/hostapd /var/log
rm -f /var/run/nac-state.json /tmp/nac-ctrl-*.sock

log "Creating VLAN-aware Linux bridge br0 (default quarantine PVID 999)..."
ip link del br0 2>/dev/null || true
ip link add name br0 type bridge vlan_filtering 1 vlan_default_pvid 999
ip link set dev br0 up

log "Configuring bridge VLANs (10, 20, 30) and SVIs..."
for vid in 10 20 30; do
    bridge vlan add vid "${vid}" dev br0 self
    ip link add link br0 name "br0.${vid}" type vlan id "${vid}"
    ip addr add "10.10.${vid}.1/24" dev "br0.${vid}"
    ip link set dev "br0.${vid}" up
done

create_access_port() {
    local ifname="$1"
    local vni="$2"
    local remote_ip="$3"

    log "Creating locked VXLAN access port ${ifname} (VNI ${vni} -> ${remote_ip})..."
    ip link del "${ifname}" 2>/dev/null || true
    ip link add "${ifname}" type vxlan id "${vni}" local "${AUTH_IP}" remote "${remote_ip}" dev eth0 dstport 4789 nolearning
    ip link set dev "${ifname}" master br0
    ip link set dev "${ifname}" up
    bridge vlan del vid 1 dev "${ifname}" 2>/dev/null || true
    bridge vlan add vid 999 dev "${ifname}" pvid untagged
    bridge link set dev "${ifname}" learning on locked on mab on
}

create_access_port swp1 101 172.28.0.31
create_access_port swp2 102 172.28.0.32
create_access_port swp3 103 172.28.0.33
create_access_port swp4 104 172.28.0.34

log "Creating hostapd dynamic-VLAN dummy interfaces hv1..hv4..."
for i in 1 2 3 4; do
    for vid in 10 20 30; do
        dum="hv${i}_${vid}"
        ip link del "${dum}" 2>/dev/null || true
        ip link add "${dum}" type dummy
        ip link set dev "${dum}" up
    done
done

log "Applying nftables cross-VLAN isolation rules..."
nft -f - <<'EOF'
flush ruleset
table inet nac_isolation {
    chain input {
        type filter hook input priority 0; policy accept;
        iifname "br0.10" ip daddr { 10.10.20.0/24, 10.10.30.0/24 } counter drop
        iifname "br0.20" ip daddr { 10.10.10.0/24, 10.10.30.0/24 } counter drop
        iifname "br0.30" ip daddr { 10.10.10.0/24, 10.10.20.0/24 } counter drop
    }
    chain forward {
        type filter hook forward priority 0; policy drop;
        counter drop
    }
}
EOF

log "Starting dnsmasq DHCP server on VLAN SVIs..."
dnsmasq -C /etc/dnsmasq.conf --log-facility=/var/log/dnsmasq.log

log "Starting hostapd wired authenticators on swp1..swp4..."
for i in 1 2 3 4; do
    rm -f "/var/run/hostapd/swp${i}"
    hostapd -dd -t "/etc/hostapd/swp${i}.conf" >"/var/log/hostapd-swp${i}.log" 2>&1 &
done

log "Waiting for hostapd control sockets /var/run/hostapd/swp1..swp4..."
for _ in $(seq 1 30); do
    if [ -S /var/run/hostapd/swp1 ] && [ -S /var/run/hostapd/swp2 ] && \
       [ -S /var/run/hostapd/swp3 ] && [ -S /var/run/hostapd/swp4 ]; then
        break
    fi
    sleep 0.2
done

for i in 1 2 3 4; do
    if [ ! -S "/var/run/hostapd/swp${i}" ]; then
        log "ERROR: /var/run/hostapd/swp${i} did not appear"
        tail -n 30 "/var/log/hostapd-swp${i}.log" || true
        exit 1
    fi
done

log "Launching nac-controller.py..."
exec python3 -u /usr/local/bin/nac-controller.py
