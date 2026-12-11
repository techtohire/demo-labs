#!/usr/bin/env bash
set -euo pipefail

# Safe teardown for the FRR EVPN/VXLAN lab.
# Only tears down this Compose project and removes any leftover host-side
# veth-evpn-* interfaces. Never touches unrelated Docker labs or networks.

log() {
    printf '[teardown-fabric] %s\n' "$*"
}

run_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    else
        sudo -n "$@"
    fi
}

main() {
    log "Stopping and removing FRR EVPN/VXLAN lab containers and underlay network..."
    docker compose down --remove-orphans

    local leftover
    leftover="$(ip -o link show | awk -F': ' '{print $2}' | cut -d'@' -f1 | grep '^veth-evpn-' || true)"
    if [ -n "$leftover" ]; then
        while IFS= read -r iface; do
            [ -n "$iface" ] || continue
            log "Removing leftover host interface: ${iface}"
            run_root ip link del "$iface" 2>/dev/null || true
        done <<< "$leftover"
    fi

    log "Teardown complete."
}

main "$@"
