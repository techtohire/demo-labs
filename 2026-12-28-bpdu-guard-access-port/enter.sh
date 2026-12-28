#!/bin/bash
set -e
cd "$(dirname "$0")"
if [[ $1 != private ]]; then
 exec unshare --mount --propagation private --net --pid --fork --kill-child bash enter.sh private "$@"
fi
shift
[[ $$ == 1 && $(ip -o link | wc -l) == 1 ]] || exit 1
mount -t tmpfs tmpfs /run
touch /run/bpduguard-private
trap 'bash clean.sh' EXIT
export PS1='lab$ ' HISTFILE=/dev/null
if (($#)); then bash "$@"; else bash --noprofile --norc -i; fi
