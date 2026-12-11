#!/bin/bash
set -euo pipefail

# strongSwan CHILD_SA updown hook for XFRM interfaces.
# Never call swanctl synchronously here (deadlock risk with charon VICI lock).

IF_ID="${PLUTO_IF_ID_OUT:-${PLUTO_IF_ID_IN:-}}"

# Normalize hex or decimal if_id to XFRM interface name
case "${IF_ID}" in
    101|0x65|0x00000065)
        XFRM_DEV="xfrm1"
        IF_ID_HEX="0x00000065"
        ;;
    102|0x66|0x00000066)
        XFRM_DEV="xfrm2"
        IF_ID_HEX="0x00000066"
        ;;
    *)
        case "${PLUTO_CONNECTION:-}" in
            *transit1*)
                XFRM_DEV="xfrm1"
                IF_ID_HEX="0x00000065"
                ;;
            *transit2*)
                XFRM_DEV="xfrm2"
                IF_ID_HEX="0x00000066"
                ;;
            *)
                exit 0
                ;;
        esac
        ;;
esac

case "${PLUTO_VERB:-}" in
    up-client|up-host)
        ip link set dev "${XFRM_DEV}" up
        echo "[xfrm-updown] ${PLUTO_VERB}: brought ${XFRM_DEV} UP (conn=${PLUTO_CONNECTION:-} if_id=${IF_ID})" >&2
        ;;
    down-client|down-host)
        # During unique=replace or rekey overlap, another SA pair for the same if_id
        # may already be installed. Each CHILD_SA installs 2 XFRM states (in + out).
        # Only bring the XFRM interface down if no replacement SA remains.
        state_count=$(ip xfrm state show 2>/dev/null | grep -c "if_id ${IF_ID_HEX}" || true)
        if [ "${state_count}" -le 2 ]; then
            ip link set dev "${XFRM_DEV}" down
            echo "[xfrm-updown] ${PLUTO_VERB}: brought ${XFRM_DEV} DOWN (conn=${PLUTO_CONNECTION:-} if_id=${IF_ID} states=${state_count})" >&2
        else
            echo "[xfrm-updown] ${PLUTO_VERB}: kept ${XFRM_DEV} UP (replacement SA present, states=${state_count})" >&2
        fi
        ;;
    *)
        ;;
esac

exit 0
