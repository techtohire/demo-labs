export LAB_STATE=/tmp/pangolin-ztna-demo-$UID
dc() { docker compose -p pangolin-ztna-demo "$@"; }
prepare() (
  set -eu
  umask 077
  mkdir "$LAB_STATE"
  sed "s/REPLACE_AT_RUNTIME/$(openssl rand -hex 32)/" config.example.yml > "$LAB_STATE/config.yml"
)
connect_site() {
  read -rs -p 'Newt ID: ' NEWT_ID; echo
  read -rs -p 'Newt secret: ' NEWT_SECRET; echo
  export NEWT_ID NEWT_SECRET
  dc up -d newt
}
ports() {
  for svc in $(dc ps --services); do
    echo "$svc"
    docker port "$(dc ps -q "$svc")"
  done
}
teardown() {
  dc down -v --remove-orphans || return
  rm -f "$LAB_STATE/config.yml"
  rmdir "$LAB_STATE"
  unset NEWT_ID NEWT_SECRET
}
