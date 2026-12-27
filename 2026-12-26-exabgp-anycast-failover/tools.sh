dc() { docker compose -p exabgp-anycast-demo "$@"; }
run() { local node=$1; shift; docker exec "exabgp-anycast-demo-$node-1" "$@"; }
vip=203.0.113.80
url=http://$vip:8080/health
links() {
    if (( EUID == 0 )); then bash wire.sh; else sudo bash wire.sh; fi
    run client ip route replace default via 10.77.0.2
    run a ip route replace 10.77.0.0/29 via 10.77.1.2
    run b ip route replace 10.77.0.0/29 via 10.77.2.2
}
http_up() {
    dc exec -Td "$1" sh -c 'echo $$ >/tmp/http.pid; exec python service.py'
}
http_stop() { run "$1" sh -c 'kill "$(cat /tmp/http.pid)"'; }
speaker() {
    dc exec -Td "$1" sh -c "exec exabgp /lab/$1.conf >/tmp/bgp.log 2>&1"
}
edge() { run edge vtysh -c "$1"; }
bgp() { edge "show bgp ipv4 unicast $vip/32"; }
rib() { edge "show ip route $vip/32"; }
fib() { run edge ip route show "$vip/32"; }
peers() { edge "show bgp ipv4 unicast summary" | cut -c1-92; }
checks() { run "$1" tail -n "${2:-8}" /tmp/check.log; }
request() { run client wget -T 2 -qO- "$url"; }
requests() { for i in {1..5}; do request; sleep 0.5; done; }
boot() {
    dc up -d --no-build
    links
    for node in a b; do
        run "$node" ip addr replace "$vip/32" dev lo
        http_up "$node"
    done
    dc exec -Td edge bash /lab/edge.sh
    sleep 3
    speaker a
    speaker b
}

states() {
    edge "show bgp neighbors" | grep -E 'BGP neighbor is|BGP state'
}
set_as_b() {
    run edge vtysh -c 'configure terminal' -c 'router bgp 65000' \
        -c "neighbor 10.77.2.3 remote-as $1"
}
signal_check() {
    run a sh -c "kill -$1 \$(cat /tmp/check.pid)"
}
measure() {
    local start=$(date +%s%3N)
    http_stop a
    for attempt in {1..40}; do
        if fib | grep -q 'via 10.77.2.3'; then
            echo "Stop request to observed FIB change: $(( $(date +%s%3N) - start )) ms"
            return
        fi
        sleep 0.1
    done
    return 1
}
