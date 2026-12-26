edge(){ docker compose exec -T edge vtysh -c "$1"; }
peer(){ docker compose exec -T peer vtysh -c "$1"; }
bgp(){ edge 'show bgp ipv4 unicast'; }
rib(){ edge 'show ip route bgp'; }
rtr(){ edge 'show rpki cache-connection'; }
vrps(){ edge 'show rpki prefix-table'; }
received(){ edge 'show bgp ipv4 unicast neighbors 10.245.71.3 received-routes'; }
