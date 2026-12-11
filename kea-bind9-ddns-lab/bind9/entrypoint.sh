#!/bin/sh
set -eu

TEMPLATE_DIR="/etc/bind/zones-template"
LIVE_DIR="/var/lib/bind"
CACHE_DIR="/var/cache/bind"
RUN_DIR="/run/named"

mkdir -p "$LIVE_DIR" "$CACHE_DIR" "$RUN_DIR"

# Seed live zone files from read-only templates only when not yet present so
# git-tracked templates are never mutated and `docker compose down -v` resets state.
for src in "$TEMPLATE_DIR"/*; do
    [ -f "$src" ] || continue
    base=$(basename "$src")
    dst="$LIVE_DIR/$base"
    if [ ! -f "$dst" ]; then
        cp "$src" "$dst"
    fi
done

chown -R bind:bind "$LIVE_DIR" "$CACHE_DIR" "$RUN_DIR"
chmod 0755 "$LIVE_DIR" "$CACHE_DIR" "$RUN_DIR"
chmod 0644 "$LIVE_DIR"/db.*

/usr/bin/named-checkconf /etc/bind/named.conf

exec /usr/sbin/named -u bind -g -c /etc/bind/named.conf
