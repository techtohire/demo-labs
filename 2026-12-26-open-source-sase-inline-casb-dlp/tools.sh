dc() { docker compose -p sase-casb-dlp-demo "$@"; }
client() { dc exec -T sase-client sh /client.sh "$@"; }
alerts() { dc exec -T sase-proxy cat /logs/sase-alerts.jsonl; }
inventory() {
  for cmd in 'ps -a' 'network ls' 'volume ls'; do
    docker $cmd --filter label=lab=sase-casb-dlp-demo -q | awk -v name="$cmd" 'END{print name,":",NR,"lab resources"}'
  done
}
guard() {
  for cmd in 'ps -a' 'network ls' 'volume ls'; do
    for f in name=sase-casb-dlp-demo label=lab=sase-casb-dlp-demo label=com.docker.compose.project=sase-casb-dlp-demo; do
      ids=$(docker $cmd --filter "$f" -q) || return 1
      if [ -n "$ids" ]; then echo "Project already present"; return 1; fi
    done
  done
  python3 -c 'import socket
for port in (28761,28762):
    with socket.socket() as s: s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",port))'
}
proxy() {
  LAB_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(20))') BYPASS="$1" docker compose -p sase-casb-dlp-demo up -d sase-proxy || return 1
  for i in {1..40}; do
    if dc exec -T sase-proxy cat /home/mitmproxy/.mitmproxy/mitmproxy-ca-cert.pem 2>/dev/null |
        dc exec -T sase-client sh -c 'cat >/public/gateway.pem && test -s /public/gateway.pem && cp /public/gateway.pem /usr/local/share/ca-certificates/gateway.crt && update-ca-certificates' 2>/dev/null &&
        client read >/dev/null 2>&1; then echo 'Gateway ready. Public CA installed.'; return 0; fi
    sleep 1
  done
  return 1
}
bypass() { proxy '^pinned-app:443$'; }
