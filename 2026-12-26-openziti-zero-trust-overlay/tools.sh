dc() { docker compose -p openziti-ztna-demo "$@"; }
run() { local node=$1; shift; docker exec -i "openziti-ztna-demo-$node-1" "$@"; }
ziti() { run ctrl ziti "$@"; }
login() { run ctrl bash -c 'ziti edge login ctrl:1280 -u admin -p "$(cat password)" -y'; }
ready() {
  for n in {1..60}; do login >/dev/null 2>&1 && return; sleep .5; done
  return 1
}
token() {
  run ctrl cat "$1.jwt" | run "$1" bash -ec "umask 077; cat > tmp.jwt; mv tmp.jwt $1.jwt" && run ctrl rm "$1.jwt"
}
router_up() {
  ziti edge create edge-router router -o router.jwt &&
  token router &&
  ziti edge create edge-router-policy endpoints --edge-router-roles '@router' --identity-roles '#all' &&
  ziti edge create service-edge-router-policy transit --edge-router-roles '@router' --service-roles '#apps'
}
ssh_setup() {
  run client cat /root/.ssh/id_ed25519.pub | run ssh bash -c 'cat > /etc/ssh/mike.pub'
  run ssh cat /etc/ssh/ssh_host_ed25519_key.pub | run client bash -c 'echo "shell.ziti $(cat)" > /root/.ssh/known_hosts'
}
client() { run client "$@"; }
web() { client curl -fsS --max-time 4 http://portal.ziti; }
shell() { client ssh -o BatchMode=yes -o ConnectTimeout=4 mike@shell.ziti 'whoami; hostname'; }
cleanup() {
  dc down -v --remove-orphans
  local filter=label=lab=openziti-ztna-demo
  docker ps -aq --filter "$filter" | xargs -r docker rm -f
  docker network ls -q --filter "$filter" | xargs -r docker network rm
  docker volume ls -q --filter "$filter" | xargs -r docker volume rm
}
service_pair() {
  ziti edge create config "$1-in" intercept.v1 "$(cat "$1.in")" &&
  ziti edge create config "$1-out" host.v1 "$(cat "$1.out")" &&
  ziti edge create service "$1" -c "$1-in,$1-out" -a apps
}
grant() {
  ziti edge create service-policy access Dial --identity-roles '#clients' --service-roles '#apps'
}
publish() {
  ziti edge create service-policy publish Bind --identity-roles '#hosts' --service-roles '#apps'
}
advise() { ziti edge policy-advisor identities -q "$1" "${2:-web}"; }
revoke() { ziti edge delete service-policy access; }
ports() {
  docker inspect openziti-ztna-demo-{web,ssh}-1 --format '{{.Name}} published = {{json .HostConfig.PortBindings}}'
}
networks() {
  docker inspect openziti-ztna-demo-{client,host,web,ssh}-1 | jq -r '.[]|.Name, (.NetworkSettings.Networks|to_entries[]|"  "+.key+"  "+.value.IPAddress)'
}
identities() {
  ziti edge list identities -j | jq -c '.data[]|{name,roles:.roleAttributes,disabled,auth:(.authenticators|keys),pending:(.enrollment|keys)}'
}
policies() {
  ziti edge list service-policies -j | jq -c '.data[]|{name,type,semantic,who:.identityRoles,what:.serviceRoles}'
}
visible() {
  ziti edge list identity services client -j | jq '[.data[].name]'
}
bindings() {
  ziti fabric list terminators -j | jq -c '.data[]|{service:.service.name,router:.router.name,binding,hostId}'
}
events() {
  docker logs openziti-ztna-demo-client-1 2>&1 | grep -E 'registered DNS entry|starting intercepting|connected to controller|connected. EdgeRouter|removing intercept' | sed 's/^.*() //' | tail -6
}
host_log() {
  docker logs openziti-ztna-demo-host-1 2>&1 | jq -Rr 'fromjson? | select(.msg|test("hosting service|successful connection")) | [.service,(.msg | split("->")[0])]|join(" ")' | tail -5
}
direct_web() { client curl -sS --connect-timeout 2 http://10.203.2.80; }
direct_ssh() { client ssh -T -o ConnectTimeout=2 mike@10.203.2.22; }
