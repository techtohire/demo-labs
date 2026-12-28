#!/bin/bash
set -eu
case "$1" in
 feeds|collect|check) ;;
 *) exit 2 ;;
esac
docker compose -p watcher-v2-demo exec -T watcher python manage.py shell < "$(dirname "$0")/$1.py"
