#!/bin/bash
set -e
cd "$(dirname "$0")"
cleanup(){
 for n in stormctl-tx stormctl-rx stormctl-sw; do
   if [ -e "/run/netns/$n" ]; then
     ip netns del "$n"
     echo "Removed $n"
   fi
 done
}
for n in stormctl-tx stormctl-rx stormctl-sw; do
 if [ -e "/run/netns/$n" ]; then echo "$n exists"; exit 1; fi
done
trap cleanup EXIT
trap 'exit 1' HUP TERM INT
ip netns add stormctl-sw
ip netns exec stormctl-sw bash --noprofile --rcfile ./console -i
