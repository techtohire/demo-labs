#!/bin/bash
# Lab service manager (unprivileged, loopback only). Usage: svc.sh {start|stop|restart|reload} {dns|app|proxy|all}
ROOT=~/oi-lab
cd "$ROOT" || exit 1
RUN="$ROOT/sandbox/run"; LOG="$ROOT/sandbox/logs"; PY=/usr/bin/python3
mkdir -p "$RUN" "$LOG"
declare -A CMD=(
  [dns]="$PY $ROOT/lab/lab_dns.py $ROOT/sandbox/dns_records.json"
  [app]="$PY $ROOT/lab/lab_app.py $ROOT/sandbox/app.conf"
  [proxy]="$PY $ROOT/lab/lab_proxy.py $ROOT/sandbox/proxy.conf"
)
_pidfile(){ echo "$RUN/$1.pid"; }
_alive(){ local p; p=$(cat "$(_pidfile $1)" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null; }
start(){ local s=$1; if _alive "$s"; then echo "$s already running (pid $(cat $(_pidfile $s)))"; return; fi
  nohup ${CMD[$s]} >>"$LOG/$s.log" 2>&1 & echo $! > "$(_pidfile $s)"; sleep 0.6
  _alive "$s" && echo "$s started (pid $(cat $(_pidfile $s)))" || { echo "$s FAILED to start; tail log:"; tail -3 "$LOG/$s.log"; }; }
stop(){ local s=$1 p; p=$(cat "$(_pidfile $s)" 2>/dev/null)
  if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then kill "$p" 2>/dev/null; sleep 0.3; echo "$s stopped (was pid $p)"; else echo "$s not running"; fi
  rm -f "$(_pidfile $s)"; }
reload(){ local s=$1 p; p=$(cat "$(_pidfile $s)" 2>/dev/null)
  if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then kill -HUP "$p" 2>/dev/null; echo "$s reloaded via SIGHUP (pid $p)"; else echo "$s not running; use start"; fi; }
ACT=$1; SVC=$2; [ "$SVC" = all ] && SVC="dns app proxy"
for s in $SVC; do case "$ACT" in
  start) start "$s";; stop) stop "$s";; reload) reload "$s";;
  restart) stop "$s"; start "$s";; *) echo "usage: svc.sh {start|stop|restart|reload} {dns|app|proxy|all}"; exit 1;; esac; done
