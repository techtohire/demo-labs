#!/bin/sh
set -eu
ip netns exec client udhcpc -B -i lan -n -q -t 2 -T 2 -s /lab/apply.sh
