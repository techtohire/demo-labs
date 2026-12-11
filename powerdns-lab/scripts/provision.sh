#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$REPO_ROOT/docker-compose.yml"
COMPOSE_PROJECT="powerdns-lab"
AUTH_IMAGE="powerdns/pdns-auth-49:4.9.20"

ZONE="lab.example"
PRIMARY_IP="172.30.53.10"
SECONDARY_IP="172.30.53.11"
TOOLBOX_IP="172.30.53.20"
TSIG_KEY_NAME="lab-update-key"

PRIMARY_DB="$REPO_ROOT/data/primary/pdns.sqlite3"
SECONDARY_DB="$REPO_ROOT/data/secondary/pdns.sqlite3"
RECURSOR_TA="$REPO_ROOT/generated/recursor-trust-anchors.ds"
DELV_TA="$REPO_ROOT/generated/trust-anchor.delv"
TSIG_SECRET_FILE="$REPO_ROOT/generated/tsig-update.secret"

log() {
    printf '[provision] %s\n' "$*"
}

mkdir -p "$REPO_ROOT/data/primary" "$REPO_ROOT/data/secondary" "$REPO_ROOT/generated"
# Allow uid 953 (pdns) inside containers to write SQLite DB + journal/WAL files
# while keeping parent dirs owned by host user so `make clean` works without sudo.
chmod 0777 "$REPO_ROOT/data/primary" "$REPO_ROOT/data/secondary"

if [[ ! -f "$PRIMARY_DB" ]]; then
    log "Initializing primary SQLite database, loading $ZONE, signing with DNSSEC, and configuring RFC 2136 TSIG..."
    docker run --rm \
        -v "$REPO_ROOT/primary/pdns.conf:/etc/powerdns/pdns.conf:ro" \
        -v "$REPO_ROOT/zone:/etc/powerdns/zone:ro" \
        -v "$REPO_ROOT/data/primary:/var/lib/powerdns" \
        --entrypoint sh \
        "$AUTH_IMAGE" -eu -c "
            sqlite3 /var/lib/powerdns/pdns.sqlite3 < /usr/local/share/doc/pdns/schema.sqlite3.sql
            pdnsutil load-zone '$ZONE' /etc/powerdns/zone/lab.example.zone
            pdnsutil set-kind '$ZONE' primary
            pdnsutil secure-zone '$ZONE'
            pdnsutil rectify-zone '$ZONE'
            pdnsutil check-zone '$ZONE'
            pdnsutil generate-tsig-key '$TSIG_KEY_NAME' hmac-sha256 >/dev/null
            pdnsutil set-meta '$ZONE' ALLOW-DNSUPDATE-FROM '${TOOLBOX_IP}/32'
            pdnsutil set-meta '$ZONE' TSIG-ALLOW-DNSUPDATE '$TSIG_KEY_NAME'
            pdnsutil set-meta '$ZONE' SOA-EDIT-DNSUPDATE INCREASE
            pdnsutil set-meta '$ZONE' ALSO-NOTIFY '$SECONDARY_IP'
        "
else
    log "Primary SQLite database already exists; skipping re-initialization."
fi

if [[ ! -s "$RECURSOR_TA" || ! -s "$DELV_TA" || ! -s "$TSIG_SECRET_FILE" ]]; then
    log "Exporting DNSSEC trust anchors and throwaway lab TSIG fixture into generated/..."
    if docker inspect -f '{{.State.Running}}' pdns-primary 2>/dev/null | grep -qx true; then
        SHOW_ZONE_OUT="$(docker exec pdns-primary pdnsutil show-zone "$ZONE")"
        TSIG_KEYS_OUT="$(docker exec pdns-primary pdnsutil list-tsig-keys)"
    else
        SHOW_ZONE_OUT="$(docker run --rm \
            -v "$REPO_ROOT/primary/pdns.conf:/etc/powerdns/pdns.conf:ro" \
            -v "$REPO_ROOT/data/primary:/var/lib/powerdns" \
            --entrypoint pdnsutil \
            "$AUTH_IMAGE" show-zone "$ZONE")"
        TSIG_KEYS_OUT="$(docker run --rm \
            -v "$REPO_ROOT/primary/pdns.conf:/etc/powerdns/pdns.conf:ro" \
            -v "$REPO_ROOT/data/primary:/var/lib/powerdns" \
            --entrypoint pdnsutil \
            "$AUTH_IMAGE" list-tsig-keys)"
    fi

    # 1. PowerDNS Recursor trustanchorfile (zone-file format DS records)
    DS_LINES="$(printf '%s\n' "$SHOW_ZONE_OUT" | awk '/^DS = / { sub(/^DS = /, ""); sub(/ *;.*$/, ""); print }')"
    if [[ -z "$DS_LINES" ]]; then
        echo "ERROR: Failed to extract DS records from pdnsutil show-zone $ZONE" >&2
        exit 1
    fi
    printf '%s\n' "$DS_LINES" > "$RECURSOR_TA"

    # 2. BIND delv trust-anchors file (static-key format)
    DNSKEY_LINE="$(printf '%s\n' "$SHOW_ZONE_OUT" | awk '/DNSKEY = / { sub(/^.*DNSKEY = /, ""); sub(/ *;.*$/, ""); print; exit }')"
    if [[ -z "$DNSKEY_LINE" ]]; then
        echo "ERROR: Failed to extract DNSKEY from pdnsutil show-zone $ZONE" >&2
        exit 1
    fi
    # Format: lab.example. IN DNSKEY 257 3 13 <base64-key>
    KEY_OWNER="$(printf '%s\n' "$DNSKEY_LINE" | awk '{print $1}')"
    KEY_FLAGS="$(printf '%s\n' "$DNSKEY_LINE" | awk '{print $4}')"
    KEY_PROTO="$(printf '%s\n' "$DNSKEY_LINE" | awk '{print $5}')"
    KEY_ALGO="$(printf '%s\n' "$DNSKEY_LINE" | awk '{print $6}')"
    KEY_PUB="$(printf '%s\n' "$DNSKEY_LINE" | awk '{for (i=7; i<=NF; i++) printf "%s", $i; printf "\n"}')"

    cat > "$DELV_TA" <<EOF
trust-anchors {
    "${KEY_OWNER}" static-key ${KEY_FLAGS} ${KEY_PROTO} ${KEY_ALGO} "${KEY_PUB}";
};
EOF

    # 3. Throwaway lab TSIG update fixture for nsupdate -y
    TSIG_SECRET="$(printf '%s\n' "$TSIG_KEYS_OUT" | awk -v k="${TSIG_KEY_NAME}." '$1 == k {print $3; exit}')"
    if [[ -z "$TSIG_SECRET" ]]; then
        echo "ERROR: Failed to extract TSIG secret for $TSIG_KEY_NAME" >&2
        exit 1
    fi
    printf 'hmac-sha256:%s:%s\n' "$TSIG_KEY_NAME" "$TSIG_SECRET" > "$TSIG_SECRET_FILE"

    chmod 0644 "$RECURSOR_TA" "$DELV_TA" "$TSIG_SECRET_FILE"
else
    log "Generated trust anchors and TSIG fixture already exist; reusing."
fi

if [[ ! -f "$SECONDARY_DB" ]]; then
    log "Initializing secondary SQLite database with $ZONE secondary zone and autoprimary $PRIMARY_IP..."
    docker run --rm \
        -v "$REPO_ROOT/secondary/pdns.conf:/etc/powerdns/pdns.conf:ro" \
        -v "$REPO_ROOT/data/secondary:/var/lib/powerdns" \
        --entrypoint sh \
        "$AUTH_IMAGE" -eu -c "
            sqlite3 /var/lib/powerdns/pdns.sqlite3 < /usr/local/share/doc/pdns/schema.sqlite3.sql
            pdnsutil create-secondary-zone '$ZONE' '$PRIMARY_IP'
            pdnsutil add-autoprimary '$PRIMARY_IP' 'ns1.${ZONE}'
        "
else
    log "Secondary SQLite database already exists; skipping re-initialization."
fi

log "Starting PowerDNS lab stack..."
docker compose -p "$COMPOSE_PROJECT" -f "$COMPOSE_FILE" up -d --build --wait

log "Triggering initial AXFR transfer from primary to secondary..."
docker exec pdns-primary pdns_control notify "$ZONE" >/dev/null 2>&1 || true
docker exec pdns-secondary pdns_control retrieve "$ZONE" >/dev/null 2>&1 || true

PRIMARY_SERIAL=""
SECONDARY_SERIAL=""
for _ in $(seq 1 30); do
    PRIMARY_SERIAL="$(docker exec dns-toolbox dig @"$PRIMARY_IP" +short "$ZONE" SOA 2>/dev/null | awk '{print $3}')"
    SECONDARY_SERIAL="$(docker exec dns-toolbox dig @"$SECONDARY_IP" +short "$ZONE" SOA 2>/dev/null | awk '{print $3}')"
    if [[ -n "$PRIMARY_SERIAL" && "$PRIMARY_SERIAL" == "$SECONDARY_SERIAL" ]]; then
        break
    fi
    sleep 1
done

if [[ -z "$PRIMARY_SERIAL" || "$PRIMARY_SERIAL" != "$SECONDARY_SERIAL" ]]; then
    echo "ERROR: Secondary did not converge to primary SOA serial (primary='${PRIMARY_SERIAL}', secondary='${SECONDARY_SERIAL}')" >&2
    exit 1
fi

log "Lab is up and healthy! Primary & secondary SOA serial: $PRIMARY_SERIAL"
