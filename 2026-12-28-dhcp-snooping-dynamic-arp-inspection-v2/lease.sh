set -eu
cat >/run/apply <<'END'
#!/bin/sh
case "$1" in
 bound|renew) ip addr replace "$ip/24" dev "$interface";;
esac
END
chmod 700 /run/apply
ip netns exec client udhcpc -i lan -B -n -q -t 3 -T 2 -s /run/apply
