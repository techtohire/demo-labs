#!/bin/bash
# Only run in the private mount and network namespaces created by enter.sh.
[[ -f /run/bpduguard-private ]] || exit 1
for n in desk peer; do ip netns del "$n" 2>/dev/null || :; done
for dev in access stable sw; do ip link del "$dev" 2>/dev/null || :; done
ip -br link
ip netns list
