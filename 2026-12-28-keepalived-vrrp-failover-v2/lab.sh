#!/bin/sh
set -eu
dc() { docker compose -p keepalived-v2-demo "$@"; }
node=$1
shift
case "$node" in
 up) dc up -d ;;
 list) dc ps --format '{{.Service}}  {{.Image}}  {{.State}}' ;;
 a|b|client|target) dc exec -T "$node" "$@" ;;
 bg) dc exec -d "$@" ;;
 *) exit 2 ;;
esac
