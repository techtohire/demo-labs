#!/bin/sh
set -eu
pid() { docker inspect -f '{{.State.Pid}}' "$(docker compose ps -q "$1")"; }
inside() {
  target=$1; shift
  nsenter -t "$target" -n ip "$@"
}
link() {
  inside "$1" link add "$2" type veth peer name "$5" netns "$4"
  inside "$1" addr add "$3/24" dev "$2"
  inside "$4" addr add "$6/24" dev "$5"
  inside "$1" link set "$2" up
  inside "$4" link set "$5" up
}
c=$(pid client); m=$(pid monitored); t=$(pid transit); s=$(pid server)
link "$c" eth0 10.73.1.10 "$m" edge 10.73.1.2
link "$m" core 10.73.2.2 "$t" core 10.73.2.3
link "$t" edge 10.73.3.2 "$s" eth0 10.73.3.10
inside "$c" route add default via 10.73.1.2
inside "$m" route add 10.73.3.0/24 via 10.73.2.3
inside "$t" route add 10.73.1.0/24 via 10.73.2.2
inside "$s" route add default via 10.73.3.2
