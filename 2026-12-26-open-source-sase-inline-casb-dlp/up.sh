set -euo pipefail
source tools.sh
guard
trap 'bash down.sh' ERR
dc up -d saas-app pinned-app sase-client
dc exec -T sase-client sh -ec '
  for host in saas-app pinned-app; do
    until test -s /public/$host.crt; do sleep 0.2; done
  done
  cat /public/*.crt > /public/roots.pem
  cp /public/*.crt /usr/local/share/ca-certificates/
  update-ca-certificates'
proxy '^never$'
